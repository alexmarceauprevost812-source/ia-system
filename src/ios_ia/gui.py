"""Bureau graphique ios-ia, au style de LexOS Pro.

- En-tête « bureau » : ton fond LexOS (ou une de tes images), horloge, salutation.
- Boutons rapides des pouvoirs : un clic, sans passer par l'IA.
- Conversation en bulles : Claude en orange, Ollama en bleu ciel, écriture fluide.
- Thème et fond appliqués en direct, sans redémarrer.
- Mode « barre » : une barre en haut du bureau pour parler à ios-ia.

Toute action passe par le service système : mêmes permissions, mêmes
confirmations et même journal, qu'elle vienne de l'IA ou d'un bouton.
"""

from __future__ import annotations

import getpass
import json
import os
import queue
import sys
import threading
from datetime import datetime
from pathlib import Path

from . import liens
from . import agenda, espace, gui_docks, instance, lanceur, menu_fluide, pouvoirs
from .agent import Agent
from .apparence import (
    BUILTIN_WALLPAPERS,
    THEMES,
    add_personal_wallpaper,
    builtin_wallpaper,
    default_config_dir,
    list_personal_wallpapers,
    personal_wallpaper,
)
from .gui_theme import (
    COLORS,
    QUICK_ACTIONS,
    TEMP_BACKGROUNDS,  # noqa: F401 - conservé pour la compatibilité
    apply_user_theme,
    brain_from_agent,
    brain_style,
    bubble_colors,
    clock_text,
    greeting,
    journal_rows,
    typing_steps,
)
from .models import ActionRequest, ActionResult

try:
    import tkinter as tk
    from tkinter import filedialog, simpledialog, ttk
except ImportError:  # Permet l'import des utilitaires sur un Python minimal.
    tk = None
    ttk = None
    filedialog = None
    simpledialog = None

try:  # Pillow : afficher les fonds JPG en bannière. Facultatif.
    from PIL import Image, ImageDraw, ImageTk
except ImportError:
    Image = ImageDraw = ImageTk = None

FONT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
HERO_HEIGHT = 210


def _interface_file() -> Path:
    return default_config_dir() / "interface.json"


def load_interface_prefs() -> dict:
    try:
        data = json.loads(_interface_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_interface_prefs(prefs: dict) -> None:
    try:
        path = _interface_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass  # Une préférence d'affichage ne doit jamais bloquer l'interface.


def banner_source(prefs: dict) -> Path | None:
    """Image de la bannière : un fond LexOS intégré ou une image de « Mes fonds »."""

    if prefs.get("banniere_perso"):
        found = personal_wallpaper(str(prefs["banniere_perso"]))
        if found:
            return found
    return builtin_wallpaper(str(prefs.get("banniere", "lexos-pro"))) or builtin_wallpaper("lexos-pro")


def user_first_name(prefs: dict | None = None) -> str:
    """Prénom affiché : « nom » dans interface.json, sinon le nom d'utilisateur du compte."""

    if prefs and isinstance(prefs.get("nom"), str) and prefs["nom"].strip():
        return prefs["nom"].strip()[:30]
    try:
        name = getpass.getuser()
    except Exception:  # noqa: BLE001 - un nom d'utilisateur introuvable n'est pas grave
        return ""
    return "" if name.lower() in {"root", "administrateur", "administrator"} else name[:1].upper() + name[1:]


def round_rect(canvas, x1, y1, x2, y2, radius, **options):
    """Rectangle aux coins arrondis (Tkinter n'en a pas)."""

    r = max(2, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = (x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
              x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1)
    return canvas.create_polygon(points, smooth=True, **options)


class RoundButton:
    """Bouton aux coins arrondis, dessiné sur un Canvas, avec survol."""

    def __init__(self, parent, text, command=None, fill=None, outline=None, fg=None,
                 hover_fill=None, hover_fg=None, font=None, padx=16, pady=9, radius=16):
        from tkinter import font as tkfont

        self.command = command
        self.fill = fill or "#120C07"
        self.outline = outline or COLORS["accent"]
        self.fg = fg or COLORS["accent_light"]
        self.hover_fill = hover_fill or COLORS["accent"]
        self.hover_fg = hover_fg or "#160B02"
        bg = parent.cget("bg")
        self.font = font or (FONT, 10, "bold")
        measure = tkfont.Font(font=self.font)
        width = measure.measure(text) + 2 * padx
        height = measure.metrics("linespace") + 2 * pady
        self.canvas = tk.Canvas(parent, width=width, height=height, bg=bg, highlightthickness=0,
                                cursor="hand2" if command else "arrow")
        self.shape = round_rect(self.canvas, 1, 1, width - 1, height - 1, radius,
                                fill=self.fill, outline=self.outline, width=1.5)
        self.label = self.canvas.create_text(width / 2, height / 2, text=text, fill=self.fg,
                                             font=self.font)
        if command:
            self.canvas.bind("<Enter>", lambda e: self._paint(True))
            self.canvas.bind("<Leave>", lambda e: self._paint(False))
            self.canvas.bind("<Button-1>", lambda e: self.command())

    def _paint(self, hover: bool) -> None:
        self.canvas.itemconfigure(self.shape, fill=self.hover_fill if hover else self.fill)
        self.canvas.itemconfigure(self.label, fill=self.hover_fg if hover else self.fg)

    def configure(self, text=None, fg=None) -> None:
        if text is not None:
            self.canvas.itemconfigure(self.label, text=text)
        if fg is not None:
            self.fg = fg
            self.canvas.itemconfigure(self.label, fill=fg)

    def pack(self, **options):
        self.canvas.pack(**options)
        return self

    def grid(self, **options):
        self.canvas.grid(**options)
        return self


UNDO_LINE = "↩️ Annuler cette action"
_UNDO_HANDLER = [None]   # rempli par la fenêtre ios-ia


def _undo_clicked() -> None:
    if callable(_UNDO_HANDLER[0]):
        _UNDO_HANDLER[0]()


def split_undo(text: str) -> tuple[str, bool]:
    """Enlève la ligne « Annuler » du texte : elle devient un lien cliquable."""
    if UNDO_LINE not in text:
        return text, False
    return "\n".join(line for line in text.splitlines() if line.strip() != UNDO_LINE).rstrip(), True


def _open_link(path) -> None:
    """Clic sur un chemin : on l'ouvre (un programme n'est jamais lancé, seul son dossier s'ouvre)."""
    problem = liens.open_link(path)
    if problem:
        from tkinter import messagebox
        messagebox.showwarning("ios-ia", problem)


def _edit_menu(widget, readonly: bool = False) -> None:
    """Clic droit : Couper / Copier / Coller / Tout sélectionner (copier-coller à la souris)."""
    menu = tk.Menu(widget, tearoff=0, bg=COLORS["surface"], fg=COLORS["text"],
                   activebackground=COLORS["accent"], activeforeground="#160B02")
    if not readonly:
        menu.add_command(label="Couper", command=lambda: widget.event_generate("<<Cut>>"))
    menu.add_command(label="Copier", command=lambda: (widget.selection_range(0, "end") if not widget.selection_present()
                                                      else None, widget.event_generate("<<Copy>>")))
    if not readonly:
        menu.add_command(label="Coller", command=lambda: widget.event_generate("<<Paste>>"))
    menu.add_separator()
    menu.add_command(label="Tout sélectionner", command=lambda: (widget.focus_set(), widget.selection_range(0, "end")))

    def show(event) -> None:
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
    widget.bind("<Button-3>", show)


def _magic_enabled() -> bool:
    try:
        from .permissions import Permission, PermissionPolicy
        return PermissionPolicy.from_file().for_action("run_command") != Permission.DENY
    except (OSError, ValueError):
        return False


class ActionConfirmDialog:
    """Boîte de confirmation sombre, avec refus comme choix par défaut."""

    def __init__(self, parent, request: ActionRequest) -> None:
        self.result = False
        from .terminal import TerminalIA

        magic = request.name in {"run_command", "run_plan", "look_screen"}
        action_text = {"run_plan": "exécuter ce plan proposé par Claude",
                       "run_command": "exécuter cette commande proposée par Claude",
                       "look_screen": "voir ton écran"}.get(request.name) or TerminalIA.describe(request)
        self.window = tk.Toplevel(parent)
        self.window.title("Autorisation requise — ios-ia")
        self.window.configure(bg=COLORS["surface"], padx=28, pady=24,
                              highlightthickness=2, highlightbackground=COLORS["accent"])
        self.window.resizable(False, False)
        # Avec l'îlot seul, la fenêtre principale est cachée : une fenêtre « transient »
        # d'une fenêtre cachée reste cachée elle aussi (Windows) — la demande
        # d'autorisation devenait invisible et ios-ia attendait. On ne l'attache
        # donc à la fenêtre principale que si celle-ci est affichée.
        visible_parent = parent.winfo_viewable()
        if visible_parent:
            self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self._refuse)
        self.window.bind("<Escape>", lambda event: self._refuse())

        tk.Label(self.window, text="L’IA demande ton autorisation", bg=COLORS["surface"],
                 fg=COLORS["accent"], font=(FONT, 15, "bold")).pack(anchor="w")
        tk.Label(self.window, text=f"L’IA veut {action_text}.", bg=COLORS["surface"],
                 fg=COLORS["text"], font=(FONT, 11), wraplength=460,
                 justify="left").pack(anchor="w", pady=(18, 6))
        if magic:
            # Le mode magique : on montre la commande EXACTE, avec sa couleur.
            color = {"vert": "#3FB950", "orange": "#F0883E"}.get(request.arguments.get("_couleur"), "#F85149")
            preview = str(request.arguments.get("_apercu", ""))
            first, _, command = preview.partition("\n")
            tk.Label(self.window, text=first, bg=COLORS["surface"], fg=color, font=(FONT, 10, "bold"),
                     wraplength=460, justify="left").pack(anchor="w", pady=(2, 6))
            image_path = request.arguments.get("_image")
            if request.name == "look_screen" and image_path:
                # La vue : on MONTRE l'image exacte qui partirait à Claude.
                try:
                    from PIL import Image as _Image, ImageTk as _ImageTk

                    shot = _Image.open(image_path)
                    shot.thumbnail((560, 340))
                    self._shot = _ImageTk.PhotoImage(shot)
                    tk.Label(self.window, image=self._shot, bg="#0B0B0F", highlightthickness=1,
                             highlightbackground=color).pack(anchor="w", pady=(0, 6))
                except Exception:  # noqa: BLE001
                    tk.Label(self.window, text=f"(aperçu impossible : ouvre {image_path})", bg=COLORS["surface"],
                             fg=COLORS["muted"], font=(FONT, 9)).pack(anchor="w")
            rows = sum(1 + len(line) // 60 for line in command.splitlines()) or 1
            box = tk.Text(self.window, height=min(16, rows), width=62, wrap="char",
                          bg="#0B0B0F", fg="#E6EDF3", relief="flat", font=("DejaVu Sans Mono", 10),
                          highlightthickness=1, highlightbackground=color, padx=10, pady=8)
            box.insert("1.0", command)
            box.configure(state="disabled")
            box.pack(anchor="w", pady=(0, 6))
            from .magie import signature_word
            self.defi = request.arguments.get("_defi") or signature_word(request.arguments.get("_couleur", "rouge"))
            if self.defi == "oui":
                sign_text = "C'est toi qui as le dernier mot. Pour signer, tape « oui » ici :"
            elif self.defi == "OUI":
                sign_text = "Commande DANGEREUSE. Pour signer, tape « OUI » EN MAJUSCULES :"
            else:
                sign_text = ("Commande DANGEREUSE. Pour signer, retape le NOM de ce qui sera effacé "
                             "(tu peux le copier-coller avec la souris) :")
            tk.Label(self.window, text=sign_text, wraplength=470, justify="left",
                     bg=COLORS["surface"], fg=COLORS["text"], font=(FONT, 10)).pack(anchor="w", pady=(6, 4))
            if self.defi not in {"oui", "OUI"}:
                # Le nom à retaper, dans une case qu'on peut sélectionner et copier (clic droit › Copier).
                shown_name = tk.Entry(self.window, width=max(12, min(46, len(self.defi) + 2)), justify="center",
                                      bg=COLORS["surface"], fg=color, relief="flat", font=(FONT, 12, "bold"),
                                      readonlybackground=COLORS["surface"], highlightthickness=0)
                shown_name.insert(0, self.defi)
                shown_name.configure(state="readonly")
                shown_name.pack(anchor="w", pady=(0, 4))
                _edit_menu(shown_name, readonly=True)
            self.signature = tk.StringVar()
            entry = tk.Entry(self.window, textvariable=self.signature,
                             width=10 if self.defi in {"oui", "OUI"} else max(12, min(46, len(self.defi) + 2)),
                             justify="center",
                             bg="#0B0B0F", fg="#FFFFFF", relief="flat", insertbackground="#FFFFFF",
                             insertwidth=3, highlightthickness=2, highlightbackground=color,
                             highlightcolor=color, font=(FONT, 14, "bold"))
            entry.pack(anchor="w", ipady=5)
            entry.bind("<Return>", lambda event: self._allow())
            _edit_menu(entry)
            self.sign_entry = entry
        tk.Label(self.window, text="Rien ne se fait sans ton accord. Refuser est le choix par défaut.",
                 bg=COLORS["surface"], fg=COLORS["muted"], font=(FONT, 9)).pack(anchor="w", pady=(0, 22))

        buttons = tk.Frame(self.window, bg=COLORS["surface"])
        buttons.pack(fill="x")
        refuse = tk.Button(buttons, text="Refuser", command=self._refuse, bg=COLORS["surface_alt"],
                           fg=COLORS["text"], activebackground=COLORS["border"],
                           activeforeground=COLORS["text"], relief="flat", padx=24, pady=9,
                           font=(FONT, 10))
        refuse.pack(side="left")
        allow = tk.Button(buttons, text="Autoriser", command=self._allow, bg=COLORS["accent"], fg="#160B02",
                          activebackground=COLORS["accent_light"], activeforeground="#160B02",
                          disabledforeground="#6E6E78",
                          relief="flat", padx=24, pady=9, font=(FONT, 10, "bold"))
        allow.pack(side="right")
        if magic:
            from .magie import challenge_ok

            def follow(*_args) -> None:
                ok = challenge_ok(self.signature.get(), self.defi)
                allow.configure(state="normal" if ok else "disabled",
                                bg=COLORS["accent"] if ok else COLORS["surface_alt"])
            self.signature.trace_add("write", follow)
            follow()

        self.window.update_idletasks()
        if visible_parent:
            x = parent.winfo_rootx() + (parent.winfo_width() - self.window.winfo_width()) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - self.window.winfo_height()) // 2
        else:   # centrée sur l'écran, juste sous l'îlot
            x = (self.window.winfo_screenwidth() - self.window.winfo_width()) // 2
            y = max(120, (self.window.winfo_screenheight() - self.window.winfo_height()) // 3)
        self.window.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        # Toujours DEVANT : une demande d'autorisation ne doit jamais se cacher.
        self.window.attributes("-topmost", True)
        self.window.lift()
        self.window.focus_force()
        self.window.grab_set()
        if getattr(self, "sign_entry", None) is not None:
            self.sign_entry.focus_set()
        else:
            refuse.focus_set()
        parent.wait_window(self.window)

    def _allow(self) -> None:
        signature = getattr(self, "signature", None)
        if signature is not None:
            from .magie import challenge_ok
            if not challenge_ok(signature.get(), getattr(self, "defi", "OUI")):
                self.window.bell()
                return
        self.result = True
        self.window.destroy()

    def _refuse(self) -> None:
        self.result = False
        self.window.destroy()


class Bubble:
    """Bulle de conversation aux coins arrondis, qui se redimensionne avec la fenêtre."""

    PAD_X, PAD_Y, RADIUS = 18, 12, 18

    def __init__(self, parent, kind: str, title: str, wrap: int) -> None:
        self.fill, self.border, self.title_color = bubble_colors(kind)
        self.text_color = COLORS["accent_light"] if kind == "user" else COLORS["text"]
        self.title = title
        self.body = ""
        self.wrap = wrap
        self.canvas = tk.Canvas(parent, bg=COLORS["surface"], highlightthickness=0, height=10, width=10)
        self.redraw()

    def set_text(self, text: str) -> None:
        self.body = text
        self._paths = None
        self.redraw()

    def _links(self):
        """Cherchés une seule fois par texte (pas à chaque redessin)."""
        if getattr(self, "_paths", None) is None or getattr(self, "_paths_for", None) != self.body:
            self._paths = liens.find_paths(self.body) if len(self.body) < 6000 else []
            self._paths_for = self.body
        return self._paths

    def set_wrap(self, wrap: int) -> None:
        self.wrap = wrap
        self.redraw()

    def redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        title = c.create_text(self.PAD_X, self.PAD_Y, text=self.title, anchor="nw",
                              fill=self.title_color, font=(FONT, 9, "bold"))
        tb = c.bbox(title)
        shown, undoable = split_undo(self.body)
        body = c.create_text(self.PAD_X, tb[3] + 4, text=shown or " ", anchor="nw",
                             fill=self.text_color, font=(FONT, 11), width=self.wrap)
        bb = c.bbox(body)
        right, bottom = bb[2], bb[3]
        if undoable:
            undo = c.create_text(self.PAD_X, bottom + 8, text=UNDO_LINE + " (remet tout comme avant)", anchor="nw",
                                 fill="#FFB25B", font=(FONT, 10, "bold underline"))
            c.tag_bind(undo, "<Button-1>", lambda _e: _undo_clicked())
            c.tag_bind(undo, "<Enter>", lambda _e: c.configure(cursor="hand2"))
            c.tag_bind(undo, "<Leave>", lambda _e: c.configure(cursor=""))
            ub = c.bbox(undo)
            right, bottom = max(right, ub[2]), ub[3]
        # Les fichiers et dossiers cités deviennent des liens : un clic les ouvre.
        for path in self._links():
            link = c.create_text(self.PAD_X, bottom + 6, text=liens.label(path) + "  ↗", anchor="nw",
                                 fill=COLORS["accent"], font=(FONT, 10, "underline"))
            c.tag_bind(link, "<Button-1>", lambda _e, p=path: _open_link(p))
            c.tag_bind(link, "<Enter>", lambda _e: c.configure(cursor="hand2"))
            c.tag_bind(link, "<Leave>", lambda _e: c.configure(cursor=""))
            lb = c.bbox(link)
            right, bottom = max(right, lb[2]), lb[3]
        width = max(tb[2], right) + self.PAD_X
        height = bottom + self.PAD_Y
        shape = round_rect(c, 1, 1, width - 1, height - 1, self.RADIUS, fill=self.fill,
                           outline=self.border, width=1.5)
        c.tag_lower(shape)
        c.configure(width=width, height=height)


class ConversationView:
    """Conversation en bulles arrondies dans un widget Text (défilement natif)."""

    def __init__(self, parent) -> None:
        self.frame = tk.Frame(parent, bg=COLORS["surface"])
        self.frame.grid_columnconfigure(0, weight=1)
        self.frame.grid_rowconfigure(0, weight=1)
        self.text = tk.Text(self.frame, wrap="word", state="disabled", bg=COLORS["surface"],
                            relief="flat", padx=14, pady=12, cursor="arrow", highlightthickness=0)
        self.text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.text.yview,
                               style="iosia.Vertical.TScrollbar")
        scroll.grid(row=0, column=1, sticky="ns")
        self.text.configure(yscrollcommand=scroll.set)
        self.text.tag_configure("droite", justify="right")
        self.text.tag_configure("gauche", justify="left")
        self.bubbles: list[Bubble] = []
        self._last_width = 0
        self.text.bind("<Configure>", self._rewrap)

    def _wrap(self) -> int:
        return max(240, int(self.text.winfo_width() * 0.64))

    def _rewrap(self, _event=None) -> None:
        width = self.text.winfo_width()
        if abs(width - self._last_width) < 8:
            return
        self._last_width = width
        for bubble in self.bubbles:
            bubble.set_wrap(self._wrap())

    def add(self, kind: str, title: str, message: str, animate: bool, root) -> None:
        bubble = Bubble(self.text, kind, title, self._wrap())
        if not animate:
            bubble.set_text(message)
        self.bubbles.append(bubble)
        self.text.configure(state="normal")
        start = self.text.index("end-1c")
        self.text.window_create("end", window=bubble.canvas, padx=6, pady=6)
        self.text.insert("end", "\n")
        self.text.tag_add("droite" if kind == "user" else "gauche", start, "end-1c")
        self.text.configure(state="disabled")
        self.text.see("end")
        if animate:
            self._type(bubble, message, typing_steps(message), 0, root)

    def _type(self, bubble: Bubble, message: str, steps: list[int], index: int, root) -> None:
        try:
            bubble.set_text(message[: steps[index]])
        except tk.TclError:
            return  # bulle détruite (nouvelle conversation)
        self.text.see("end")
        if index + 1 < len(steps):
            root.after(16, self._type, bubble, message, steps, index + 1, root)

    def clear(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.bubbles.clear()


class IosIAGui:
    """Application principale, avec appels IA hors du fil graphique."""

    def __init__(self, root, agent: Agent, mode: str | None = None) -> None:
        self.root = root
        self.agent = agent
        self.pending = False
        self.closed = False
        self.ui_queue = queue.Queue()
        _UNDO_HANDLER[0] = self.undo_last   # le lien « Annuler » des réponses
        self.history: list[tuple[str, str, str]] = []  # (genre, titre, message)
        self.prefs = load_interface_prefs()
        self.mode = mode or self.prefs.get("mode", "fenetre")
        self.banner_photo = None
        self.desk_photo = None
        self.dock_photos: list = []
        self.journal = None
        self.chat_open = False
        self.attached: list[dict] = []
        self.open_windows: list[dict] = []
        self.edge = self.fav = None
        self.stats_text = "Mesure du système…"
        self.alerts = pouvoirs.AlertWatcher()
        threading.Thread(target=self._stats_worker, daemon=True).start()
        self.root.title("ios-ia — Bureau IA")
        self.root.geometry("1240x800")
        self.root.minsize(980, 660)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self._welcome()
        self.root.after(100, self._process_ui_queue)
        self.root.after(1000, self._tick)

    # --- Construction ---------------------------------------------------------

    def build(self) -> None:
        """(Re)construit toute l'interface : sert aussi au changement de thème en direct."""

        for child in self.root.winfo_children():
            child.destroy()
        for index in range(4):
            self.root.grid_rowconfigure(index, weight=0)
        self.journal = None
        self.root.configure(bg=COLORS["background"])
        self._styles()
        self.root.grid_columnconfigure(0, weight=1)
        if self.mode == "bureau":
            self.root.geometry(f"{self.root.winfo_screenwidth()}x{self.root.winfo_screenheight()}+0+0")
            self.root.attributes("-fullscreen", True)
            self.root.grid_rowconfigure(0, weight=1)
            self._build_desktop()
        else:
            self.root.attributes("-fullscreen", False)
            self.root.geometry("1240x800")
            self.root.grid_rowconfigure(2, weight=1)
            self._build_hero()
            self._build_powers()
            self._build_body()
            self._build_footer()
        self.set_brain(brain_from_agent(self.agent))
        self.refresh_journal()
        self._show_mode()

    def show_alert(self, alert: dict) -> None:
        """ios-ia te prévient : un message doux et une action PROPOSÉE (jamais faite seule)."""
        island = getattr(self, "island", None)
        if island is not None:
            island.alert(alert)
            return
        self.set_chat(True)
        self.append_message("system", f"⚠ {alert['message']}\n→ Clique « {alert['label']} » "
                                      "dans les pouvoirs, ou demande-le-moi.")

    def bring_to_front(self) -> None:
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
            self.input.focus_set()
        except (tk.TclError, AttributeError):
            pass

    def switch_mode(self, mode: str) -> None:
        self.mode = mode
        self.prefs["mode"] = mode
        save_interface_prefs(self.prefs)
        self.build()

    # --- Mode bureau plein écran --------------------------------------------------

    def _build_desktop(self) -> None:
        self.desk = tk.Canvas(self.root, bg=COLORS["background"], highlightthickness=0)
        self.desk.grid(row=0, column=0, sticky="nsew")
        pill = "#0B0806"

        # Barre ios-ia : écrire à l'IA, directement sur le bureau
        self.top_bar = tk.Frame(self.desk, bg=pill)
        tk.Label(self.top_bar, text="ia", bg=COLORS["accent"], fg="#160B02", font=(FONT, 12, "bold"),
                 padx=8, pady=1).pack(side="left", padx=(4, 8))
        self.plus_button = RoundButton(self.top_bar, "＋", self.plus_menu, font=(FONT, 13, "bold"),
                                       padx=12, pady=4, radius=14)
        self.plus_button.pack(side="left", padx=(0, 10))
        self.input = tk.Entry(self.top_bar, bg=pill, fg=COLORS["accent_light"], relief="flat",
                              insertbackground=COLORS["accent"], font=(FONT, 14))
        self.input.pack(side="left", fill="x", expand=True, ipady=5)
        self.input.bind("<Return>", lambda e: self.send_current())
        self.input.bind("<Key>", lambda e: self.set_chat(True) if e.char and e.char.isprintable() else None)
        self.send_button = RoundButton(self.top_bar, "Envoyer", self.send_current, fill=COLORS["accent"],
                                       outline=COLORS["accent"], fg="#160B02",
                                       hover_fill=COLORS["accent_light"], hover_fg="#160B02",
                                       font=(FONT, 10, "bold"), padx=18, pady=7, radius=16)
        self.send_button.pack(side="right", padx=(10, 2))

        # Boutons du coin
        self.corner = tk.Frame(self.desk, bg=COLORS["background"])
        self.brain_label = RoundButton(self.corner, "● Règles hors ligne ", None, fill=pill,
                                       outline=COLORS["border"], fg=COLORS["accent_light"],
                                       font=(FONT, 10, "bold"), padx=14, pady=8, radius=16)
        self.brain_label.pack(side="left", padx=4)
        self._button(self.corner, "Journal", self.show_journal).pack(side="left", padx=4)
        self._button(self.corner, "Réglages", self.show_settings).pack(side="left", padx=4)
        self._button(self.corner, "Mode fenêtre", lambda: self.switch_mode("fenetre")).pack(side="left", padx=4)
        self._button(self.corner, "✕", self.close).pack(side="left", padx=4)

        # Conversation au centre
        self.center = tk.Frame(self.desk, bg=COLORS["surface"])
        self.center.grid_columnconfigure(0, weight=1)
        self.center.grid_rowconfigure(0, weight=1)
        self.conversation = ConversationView(self.center)
        self.conversation.frame.grid(row=0, column=0, sticky="nsew")
        for kind, title, message in self.history:
            self.conversation.add(kind, title, message, animate=False, root=self.root)
        footer = tk.Frame(self.center, bg=COLORS["surface"])
        footer.grid(row=1, column=0, sticky="ew", padx=8, pady=(6, 0))
        self.status_label = tk.Label(footer, text="", bg=COLORS["surface"], fg=COLORS["muted"],
                                     font=(FONT, 9), anchor="w")
        self.status_label.pack(side="left")
        self._button(footer, "▴ Réduire la conversation", lambda: self.set_chat(False)).pack(side="right")

        # Dock
        self.dock = tk.Frame(self.desk, bg=pill)
        self._fill_dock()
        self.edge = self.fav = None
        if self._edge_style():
            self.edge = gui_docks.EdgeDock(self.desk, self.root)
            self.fav = gui_docks.FavDock(self.desk, self.root)

        self.desk.bind("<Configure>", lambda e: self._draw_desktop())
        self.input.focus_set()

    def set_chat(self, open_: bool) -> None:
        """Bureau normal au repos ; la conversation apparaît dès qu'on écrit."""

        if self.mode != "bureau" or open_ == self.chat_open:
            return
        self.chat_open = open_
        self._draw_desktop()

    def _stats_worker(self) -> None:
        """Mesure le système toutes les 5 secondes, hors du fil graphique."""

        import time

        while not self.closed:
            stats = {}
            try:
                stats = pouvoirs.quick_stats()
                text = pouvoirs.format_quick_stats(stats)
            except Exception:  # noqa: BLE001 - psutil absent : on n'affiche rien
                text = ""
            self.ui_queue.put(("stats", text))
            if stats:
                for alert in self.alerts.check(stats):
                    self.ui_queue.put(("alert", alert))
            if self.mode == "bureau":
                try:
                    self.ui_queue.put(("windows", lanceur.open_windows()))
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(4)

    def _edge_style(self) -> bool:
        return gui_docks.Image is not None and self.prefs.get("dock_style", "bords") == "bords"

    def _pins(self) -> list:
        pins = self.prefs.get("dock")
        return pins if isinstance(pins, list) else lanceur.default_pins()

    def _app_picture(self, app, size: int = 58):
        picture = None
        path = lanceur.icon_path(app.icon) if app else None
        if path:
            try:
                picture = gui_docks.Image.open(path)
            except OSError:
                picture = None
        if picture is None:
            return None
        return gui_docks.tint(picture, self.prefs.get("icones_couleur", "originale"))

    def _place_edge(self, width: int, height: int) -> None:
        """À droite : les applications ouvertes, dans le dock de LexOS Gamer (roulette pour défiler)."""
        apps = lanceur.list_apps()
        entries = []
        for window in self.open_windows:
            app = lanceur.app_for_window(window, apps)
            name = app.name if app else window["cls"] or "?"
            picture = self._app_picture(app) or gui_docks.letter_tile(name[:1].upper(), 58)
            entries.append((name, picture, lambda w=window: self._activate(w), None))
        if not entries:
            entries.append(("Rien d'ouvert", gui_docks.letter_tile("·", 58), self.show_app_grid, None))
        self.edge.place(entries, width, 70, height - 20, icon=56, gap=12,
                        title=f"OUVERTES · {len(self.open_windows)}")

    def ios_menu(self) -> None:
        menu = self._menu()
        menu.add_cascade(label="Mon espace", menu=self._espace_submenu(menu))
        menu.add_cascade(label="Connexions", menu=self._connexions_submenu(menu))
        powers = self._menu()
        for label, action, arguments in QUICK_ACTIONS:
            powers.add_command(label=label, command=lambda a=action, g=arguments: self.run_action(a, g))
        menu.add_cascade(label="Pouvoirs", menu=powers)
        menu.add_command(label="Routines (mode travail, mode jeu…)", command=self.routines_menu)
        menu.add_separator()
        menu.add_command(label="Thème…", command=self.theme_menu)
        menu.add_command(label="Fond d'écran…", command=self.wallpaper_menu)
        colors = self._menu()
        for name in gui_docks.ICON_COLORS:
            colors.add_command(label=name.capitalize(), command=lambda n=name: self._set_icon_color(n))
        menu.add_cascade(label="Couleur des icônes", menu=colors)
        menu.add_command(label="Épingler une application…", command=self.add_app_menu)
        self._popup(menu)

    def _set_icon_color(self, name: str) -> None:
        self.prefs["icones_couleur"] = name
        save_interface_prefs(self.prefs)
        if self.fav is not None:
            self.fav.photos.clear()
        self._draw_desktop()

    def _open_store(self) -> None:
        app = lanceur.store_app()
        if app:
            self._launch(app)

    def show_app_grid(self) -> None:
        AppGrid(self)

    def _place_fav(self) -> None:
        """À gauche : tes favoris, dans les ronds d'OnionNav (roulette pour défiler)."""
        try:
            height = self.desk.winfo_height()
        except tk.TclError:
            return
        apps = lanceur.list_apps()
        entries = []
        for ident in self._pins():
            app = lanceur.find_app(ident, apps)
            if not app:
                continue
            options = {}
            picture = self._app_picture(app)
            if picture is not None:
                options["image"] = picture
            entries.append((app.name, app.name[:1].upper(), lambda a=app: self._launch(a), options))
        for name, glyph, command, filled in (
                ("Terminal ia", ">_", self._terminal, "ios-ia"), ("Agenda", str(datetime.now().day), self.show_agenda, False),
                ("Applications", "⋮⋮⋮", self.show_app_grid, False), ("ios-ia : espace, connexions, pouvoirs…", "✦",
                                                                   self.ios_menu, False)):
            options = {"filled": bool(filled)}
            if filled == "ios-ia":  # notre propre icône officielle
                logo = Path(__file__).with_name("icones") / "ios-ia-256.png"
                if logo.is_file():
                    options = {"image": gui_docks.Image.open(logo)}
            entries.append((name, glyph, command, options))
        store = lanceur.store_app(apps)
        if store:
            entries.append(("Logithèque (télécharger des applications)", "⬇", self._open_store, {}))
        entries.append(("Épingler une application", "+", self.add_app_menu, {"dashed": True}))
        self.fav.place(entries, 0, max(300, height // 2), title="FAVORIS")

    def _activate(self, window: dict) -> None:
        error = lanceur.activate_window(window["id"])
        if error:
            self.append_message("error", error)

    def launch_menu(self) -> None:
        menu = self._menu()
        menu.add_command(label="Ouvrir une application", state="disabled")
        for app in lanceur.list_apps()[:60]:
            menu.add_command(label=f"   {app.name}", command=lambda a=app: self._launch(a))
        self._popup(menu)

    def _fill_dock(self) -> None:
        for child in self.dock.winfo_children():
            child.destroy()
        self.dock_photos = []
        apps = lanceur.list_apps()
        pins = self.prefs.get("dock")
        if not isinstance(pins, list):
            pins = lanceur.default_pins(apps)
        for ident in pins:
            app = lanceur.find_app(ident, apps)
            if app:
                self._dock_item(app)
        separator = tk.Frame(self.dock, bg=COLORS["border"], width=2, height=44)
        separator.pack(side="left", padx=10, pady=6)
        for label, command in (("Terminal ia", self._terminal), ("Agenda", self.show_agenda),
                               ("Mon espace", self.espace_menu),
                               ("Connexions", self.connexions_menu), ("Pouvoirs", self.powers_menu), ("Thème", self.theme_menu),
                               ("Fond", self.wallpaper_menu), ("＋", self.add_app_menu)):
            self._dock_tool(label, command)

    def _dock_icon(self, app) -> object | None:
        if Image is None:
            return None
        path = lanceur.icon_path(app.icon)
        try:
            if path:
                image = Image.open(path).convert("RGBA").resize((40, 40))
            else:  # tuile avec l'initiale, si l'icône est introuvable
                image = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
                draw = ImageDraw.Draw(image)
                draw.rounded_rectangle((0, 0, 39, 39), 10, fill=(32, 22, 12, 255),
                                       outline=(255, 122, 0, 255), width=2)
                draw.text((14, 10), app.name[:1].upper(), fill=(255, 178, 91, 255))
            photo = ImageTk.PhotoImage(image)
        except OSError:
            return None
        self.dock_photos.append(photo)
        return photo

    def _dock_item(self, app) -> None:
        item = tk.Frame(self.dock, bg=self.dock.cget("bg"), cursor="hand2")
        item.pack(side="left", padx=6, pady=4)
        photo = self._dock_icon(app)
        icon = tk.Label(item, image=photo, bg=item.cget("bg")) if photo else tk.Label(
            item, text=app.name[:1], fg=COLORS["accent_light"], bg=item.cget("bg"), font=(FONT, 16, "bold"))
        icon.pack()
        name = tk.Label(item, text=app.name[:16], fg=COLORS["muted"], bg=item.cget("bg"), font=(FONT, 8))
        name.pack()
        for widget in (item, icon, name):
            widget.bind("<Button-1>", lambda e, a=app: self._launch(a))
            widget.bind("<Button-3>", lambda e, a=app: self._unpin(a))

    def _dock_tool(self, label: str, command) -> None:
        RoundButton(self.dock, label, command, font=(FONT, 10, "bold"), padx=14, pady=9,
                    radius=16).pack(side="left", padx=4, pady=6)

    def _terminal(self) -> None:
        error = lanceur.open_ios_ia_terminal()
        if error:
            self.append_message("error", error)

    def _launch(self, app) -> None:
        """Lance sans geler le bureau ; si l'app plante tout de suite, on le dit."""

        self.stats_hint(f"Ouverture de {app.name}…")

        def work():
            error = lanceur.launch(app)
            if error:
                self.ui_queue.put(("launch_error", error))

        threading.Thread(target=work, daemon=True).start()

    def stats_hint(self, text: str) -> None:
        try:
            self.status_label.configure(text=text)
        except (tk.TclError, AttributeError):
            pass

    def _unpin(self, app) -> None:
        pins = self.prefs.get("dock")
        if not isinstance(pins, list):
            pins = lanceur.default_pins()
        if app.ident in pins:
            pins.remove(app.ident)
            self.prefs["dock"] = pins
            save_interface_prefs(self.prefs)
            self._fill_dock()
            self._draw_desktop()

    def add_app_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=0, bg=COLORS["surface"], fg=COLORS["text"],
                       activebackground=COLORS["accent"], activeforeground="#160B02")
        menu.add_command(label="Épingler au dock (clic droit sur une icône pour l'enlever)",
                         state="disabled")
        pins = self.prefs.get("dock")
        if not isinstance(pins, list):
            pins = lanceur.default_pins()
        for app in lanceur.list_apps()[:60]:
            if app.ident not in pins:
                menu.add_command(label=f"   {app.name}", command=lambda a=app: self._pin(a))
        self._popup(menu)

    def _pin(self, app) -> None:
        pins = self.prefs.get("dock")
        if not isinstance(pins, list):
            pins = lanceur.default_pins()
        pins.append(app.ident)
        self.prefs["dock"] = pins
        save_interface_prefs(self.prefs)
        self._fill_dock()
        self._draw_desktop()

    def powers_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=0, bg=COLORS["surface"], fg=COLORS["text"],
                       activebackground=COLORS["accent"], activeforeground="#160B02")
        for label, action, arguments in QUICK_ACTIONS:
            menu.add_command(label=label, command=lambda a=action, g=arguments: self.run_action(a, g))
        menu.add_separator()
        menu.add_command(label="＋ Ajouter une image à « Mes fonds »", command=self.add_image)
        self._popup(menu)

    def _draw_desktop(self) -> None:
        canvas = self.desk
        canvas.delete("deco")
        width, height = max(canvas.winfo_width(), 800), max(canvas.winfo_height(), 600)
        source = banner_source(self.prefs)
        if Image and source:
            try:
                image = Image.open(source).convert("RGB")
                ratio = max(width / image.width, height / image.height)
                image = image.resize((int(image.width * ratio) + 1, int(image.height * ratio) + 1))
                left, top = (image.width - width) // 2, (image.height - height) // 2
                self.desk_photo = ImageTk.PhotoImage(image.crop((left, top, left + width, top + height)))
                canvas.create_image(0, 0, image=self.desk_photo, anchor="nw", tags="deco")
            except OSError:
                self.desk_photo = None
        now = datetime.now()
        canvas.create_text(42, 50, text=clock_text(now), anchor="w", fill=COLORS["text"],
                           font=(FONT, 30, "bold"), tags=("deco", "clock"))
        canvas.create_text(44, 88, text=greeting(now, user_first_name(self.prefs)), anchor="w",
                           fill=COLORS["accent_light"], font=(FONT, 11), tags=("deco", "greet"))
        self._bind_agenda(canvas)

        bottom_bar = self.prefs.get("barre_position", "haut") == "bas"
        dock_h = 0 if self.edge is not None else 86
        bar_w = min(820, width - 760) if width > 1500 else min(720, width - 80)
        bar_h = 58
        bar_y = height - dock_h - bar_h - 40 if bottom_bar else 22
        bar_x = (width - bar_w) // 2
        if not bottom_bar and width <= 1500:
            bar_y = 120  # écran étroit : sous l'horloge
        round_rect(canvas, bar_x, bar_y, bar_x + bar_w, bar_y + bar_h, 28, fill="#0B0806",
                   outline=COLORS["accent"], width=2, tags="deco")
        self._place(canvas, "top_bar", self.top_bar, bar_x + 16, bar_y + 9, bar_w - 32, bar_h - 18)

        self._place(canvas, "corner", self.corner, width - 24, 24, None, None, anchor="ne")

        # Infos du système en direct, en haut
        stats_y = bar_y + bar_h + 22 if not bottom_bar else 124
        stats_w = min(860, width - 120)
        round_rect(canvas, (width - stats_w) // 2, stats_y - 16, (width + stats_w) // 2, stats_y + 16,
                   16, fill="#0B0806", outline=COLORS["border"], width=1, tags="deco")
        canvas.create_text(width // 2, stats_y, text=self.stats_text, fill=COLORS["accent_light"],
                           font=(FONT, 10), tags=("deco", "stats"))

        card_w = min(1000, width - 160)
        card_top = stats_y + 34 if not bottom_bar else stats_y + 34
        card_bottom = (bar_y - 24) if bottom_bar else height - dock_h - 46
        card_x = (width - card_w) // 2
        if self.chat_open:
            round_rect(canvas, card_x, card_top, card_x + card_w, card_bottom, 26,
                       fill=COLORS["surface"], outline=COLORS["border"], width=2, tags="deco")
            self._place(canvas, "center", self.center, card_x + 14, card_top + 14, card_w - 28,
                        card_bottom - card_top - 28)
            canvas.itemconfigure("center", state="normal")
        else:
            self._place(canvas, "center", self.center, card_x + 14, card_top + 14, card_w - 28,
                        max(100, card_bottom - card_top - 28))
            canvas.itemconfigure("center", state="hidden")
            if self.history:
                round_rect(canvas, width // 2 - 150, stats_y + 30, width // 2 + 150, stats_y + 62, 16,
                           fill="#0B0806", outline=COLORS["accent"], width=1, tags=("deco", "reopen"))
                canvas.create_text(width // 2, stats_y + 46, text="▾ Voir la conversation",
                                   fill=COLORS["accent_light"], font=(FONT, 10, "bold"),
                                   tags=("deco", "reopen"))
                canvas.tag_bind("reopen", "<Button-1>", lambda e: self.set_chat(True))

        if self.edge is not None:
            if canvas.find_withtag("dock"):
                canvas.itemconfigure("dock", state="hidden")
            self._place_edge(width, height)
            self._place_fav()
            for tag in ("top_bar", "corner", "center"):
                canvas.tag_raise(tag)
            canvas.tag_raise("edgedock")
            canvas.tag_raise("favdock")
            return
        self.dock.update_idletasks()
        dock_w = self.dock.winfo_reqwidth() + 40
        dock_x = (width - dock_w) // 2
        dock_y = height - dock_h - 16
        round_rect(canvas, dock_x, dock_y, dock_x + dock_w, dock_y + dock_h, 30, fill="#0B0806",
                   outline=COLORS["accent"], width=2, tags="deco")
        self._place(canvas, "dock", self.dock, dock_x + 20, dock_y + (dock_h - self.dock.winfo_reqheight()) // 2,
                    None, None)
        for tag in ("top_bar", "corner", "center", "dock"):
            canvas.tag_raise(tag)

    def _place(self, canvas, tag, widget, x, y, w, h, anchor="nw") -> None:
        if not canvas.find_withtag(tag):
            canvas.create_window(x, y, window=widget, anchor=anchor, tags=tag)
        else:
            canvas.coords(tag, x, y)
        options = {}
        if w:
            options["width"] = w
        if h:
            options["height"] = h
        if options:
            canvas.itemconfigure(tag, **options)

    def show_journal(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("Journal des actions — ios-ia")
        window.configure(bg=COLORS["surface"], padx=16, pady=14)
        window.geometry("520x460")
        tree = ttk.Treeview(window, columns=("time", "action", "status", "brain"), show="headings",
                            style="iosia.Treeview")
        for column, title, width in (("time", "Heure", 60), ("action", "Action", 200),
                                     ("status", "Statut", 100), ("brain", "Cerveau", 90)):
            tree.heading(column, text=title)
            tree.column(column, width=width, stretch=True)
        tree.pack(fill="both", expand=True)
        try:
            events = self.agent.service.recent_actions(30)
        except Exception:  # noqa: BLE001
            events = []
        for row in journal_rows(events):
            action = row["action"] + (f" · {row['detail']}" if row["detail"] else "")
            tree.insert("", "end", values=(row["time"], action, row["status"], row["brain"]))
        self._button(window, "Fermer", window.destroy).pack(anchor="e", pady=(10, 0))

    def _styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("iosia.Treeview", background="#0B0A09", fieldbackground="#0B0A09",
                        foreground=COLORS["text"], bordercolor=COLORS["border"], rowheight=30,
                        font=(FONT, 9))
        style.configure("iosia.Treeview.Heading", background=COLORS["surface_alt"],
                        foreground=COLORS["accent_light"], relief="flat", font=(FONT, 9, "bold"))
        style.map("iosia.Treeview", background=[("selected", COLORS["border"])])
        style.configure("iosia.Vertical.TScrollbar", background=COLORS["surface_alt"],
                        troughcolor=COLORS["surface"], bordercolor=COLORS["surface"],
                        arrowcolor=COLORS["accent_light"])

    def _build_hero(self) -> None:
        self.hero = tk.Canvas(self.root, height=HERO_HEIGHT, bg=COLORS["background"],
                              highlightthickness=0)
        self.hero.grid(row=0, column=0, sticky="ew")
        self.hero.bind("<Configure>", lambda e: self._draw_hero())
        bar = tk.Frame(self.hero, bg=COLORS["background"])
        self.brain_label = RoundButton(bar, "● Règles hors ligne ", None, fill=COLORS["surface"],
                                       outline=COLORS["border"], fg=COLORS["accent_light"],
                                       font=(FONT, 10, "bold"), padx=14, pady=8, radius=16)
        self.brain_label.pack(side="left", padx=(0, 10))
        self._button(bar, "Nouvelle conversation", self.new_conversation).pack(side="left", padx=4)
        self._button(bar, "Barre ios-ia", self.open_bar).pack(side="left", padx=4)
        self._button(bar, "Plein écran", lambda: self.switch_mode("bureau")).pack(side="left", padx=4)
        self._button(bar, "Réglages", self.show_settings).pack(side="left", padx=4)
        self._button(bar, "Permissions", self.show_permissions).pack(side="left", padx=4)
        self.hero_bar = self.hero.create_window(0, 0, window=bar, anchor="ne")

    def _draw_hero(self) -> None:
        canvas = self.hero
        canvas.delete("deco")
        width = max(canvas.winfo_width(), 600)
        source = banner_source(self.prefs)
        if Image and source:
            try:
                image = Image.open(source).convert("RGB")
                ratio = max(width / image.width, HERO_HEIGHT / image.height)
                image = image.resize((int(image.width * ratio) + 1, int(image.height * ratio) + 1))
                top = max(0, (image.height - HERO_HEIGHT) // 3)
                left = (image.width - width) // 2
                image = image.crop((left, top, left + width, top + HERO_HEIGHT)).convert("RGBA")
                shade = Image.new("RGBA", image.size, (0, 0, 0, 0))
                draw = ImageDraw.Draw(shade)
                for x in range(0, width, 4):  # ombre à gauche pour lire le texte
                    alpha = int(225 * max(0.0, 1 - x / (width * 0.62)))
                    draw.rectangle((x, 0, x + 4, HERO_HEIGHT), fill=(0, 0, 0, alpha))
                draw.rectangle((0, HERO_HEIGHT - 60, width, HERO_HEIGHT), fill=(0, 0, 0, 90))
                image = Image.alpha_composite(image, shade)
                self.banner_photo = ImageTk.PhotoImage(image)
                canvas.create_image(0, 0, image=self.banner_photo, anchor="nw", tags="deco")
            except OSError:
                self.banner_photo = None
        canvas.create_line(0, HERO_HEIGHT - 2, width, HERO_HEIGHT - 2, fill=COLORS["accent"],
                           width=2, tags="deco")
        canvas.create_text(36, 52, text="ios-ia", anchor="w", fill=COLORS["accent"],
                           font=(FONT, 30, "bold"), tags="deco")
        canvas.create_text(38, 92, text="BUREAU IA · LEXOS", anchor="w", fill=COLORS["muted"],
                           font=(FONT, 9, "bold"), tags="deco")
        now = datetime.now()
        canvas.create_text(36, 140, text=clock_text(now), anchor="w", fill=COLORS["text"],
                           font=(FONT, 34, "bold"), tags=("deco", "clock"))
        canvas.create_text(38, 180, text=greeting(now, user_first_name(self.prefs)), anchor="w",
                           fill=COLORS["accent_light"], font=(FONT, 11), tags=("deco", "greet"))
        self._bind_agenda(canvas)
        canvas.coords(self.hero_bar, width - 24, 26)
        canvas.tag_raise(self.hero_bar)

    def _tick(self) -> None:
        if self.closed:
            return
        now = datetime.now()
        for canvas in (getattr(self, "hero", None), getattr(self, "desk", None)):
            try:
                canvas.itemconfigure("clock", text=clock_text(now))
                canvas.itemconfigure("greet", text=greeting(now, user_first_name(self.prefs)))
            except (tk.TclError, AttributeError):
                pass
        try:
            for item, minutes in agenda.due(now):
                self.set_chat(True)
                self.append_message("system", f"🔔 Rappel : « {item['title']} » dans {agenda.label(minutes)} "
                                              f"({item.get('time')}).")
                agenda.ding()
        except (OSError, ValueError):
            pass
        self.root.after(15_000, self._tick)

    def _bind_agenda(self, canvas) -> None:
        for tag in ("clock", "greet"):
            canvas.tag_bind(tag, "<Button-1>", lambda e: self.show_agenda())
            canvas.tag_bind(tag, "<Enter>", lambda e: canvas.configure(cursor="hand2"))
            canvas.tag_bind(tag, "<Leave>", lambda e: canvas.configure(cursor=""))

    def show_agenda(self) -> None:
        AgendaWindow(self)

    def _build_powers(self) -> None:
        bar = tk.Frame(self.root, bg=COLORS["background"], padx=24, pady=14)
        bar.grid(row=1, column=0, sticky="ew")
        tk.Label(bar, text="POUVOIRS", bg=COLORS["background"], fg=COLORS["muted"],
                 font=(FONT, 9, "bold")).pack(side="left", padx=(0, 12))
        for label, action, arguments in QUICK_ACTIONS:
            self._tile(bar, label, lambda a=action, g=arguments: self.run_action(a, g)).pack(
                side="left", padx=4)
        self._tile(bar, "Thème ▾", self.theme_menu).pack(side="left", padx=4)
        self._tile(bar, "Fond d'écran ▾", self.wallpaper_menu).pack(side="left", padx=4)
        self._tile(bar, "Routines ▾", self.routines_menu).pack(side="left", padx=4)
        self._tile(bar, "Agenda", self.show_agenda).pack(side="left", padx=4)
        self._tile(bar, "Mon espace ▾", self.espace_menu).pack(side="left", padx=4)
        self._tile(bar, "Connexions ▾", self.connexions_menu).pack(side="left", padx=4)

    def _build_body(self) -> None:
        body = tk.Frame(self.root, bg=COLORS["background"], padx=24)
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=COLORS["surface"], highlightthickness=1,
                        highlightbackground=COLORS["border"], padx=14, pady=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        tk.Label(left, text="Conversation", bg=COLORS["surface"], fg=COLORS["text"],
                 font=(FONT, 13, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.conversation = ConversationView(left)
        self.conversation.frame.grid(row=1, column=0, sticky="nsew")
        for kind, title, message in self.history:
            self.conversation.add(kind, title, message, animate=False, root=self.root)

        entry = tk.Frame(left, bg=COLORS["surface_alt"], padx=12, pady=10)
        entry.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        entry.grid_columnconfigure(1, weight=1)
        self.plus_button = RoundButton(entry, "＋", self.plus_menu, font=(FONT, 13, "bold"),
                                       padx=12, pady=8, radius=16)
        self.plus_button.grid(row=0, column=0, sticky="s", padx=(0, 8))
        self.input = tk.Text(entry, height=2, wrap="word", bg=COLORS["surface_alt"],
                             fg=COLORS["accent_light"], insertbackground=COLORS["accent"],
                             relief="flat", font=(FONT, 12), padx=8, pady=6)
        self.input.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        self.input.bind("<Return>", self._on_return)
        self.send_button = RoundButton(entry, "Envoyer", self.send_current, fill=COLORS["accent"],
                                       outline=COLORS["accent"], fg="#160B02",
                                       hover_fill=COLORS["accent_light"], hover_fg="#160B02",
                                       font=(FONT, 10, "bold"), padx=22, pady=10, radius=18)
        self.send_button.grid(row=0, column=2, sticky="s")
        self.input.focus_set()

        right = tk.Frame(body, bg=COLORS["surface"], highlightthickness=1,
                         highlightbackground=COLORS["border"], padx=14, pady=12, width=360)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        tk.Label(right, text="Journal des actions", bg=COLORS["surface"], fg=COLORS["text"],
                 font=(FONT, 13, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.journal = ttk.Treeview(right, columns=("time", "action", "status", "brain"),
                                    show="headings", style="iosia.Treeview")
        for column, title, width in (("time", "Heure", 50), ("action", "Action", 120),
                                     ("status", "Statut", 72), ("brain", "Cerveau", 64)):
            self.journal.heading(column, text=title)
            self.journal.column(column, width=width, minwidth=40, stretch=True)
        self.journal.grid(row=1, column=0, sticky="nsew")
        self._button(right, "Actualiser", self.refresh_journal).grid(row=2, column=0, sticky="ew",
                                                                       pady=(10, 0))

    def _build_footer(self) -> None:
        footer = tk.Frame(self.root, bg=COLORS["background"], padx=24, pady=10)
        footer.grid(row=3, column=0, sticky="ew")
        self.status_label = tk.Label(footer, text="", bg=COLORS["background"], fg=COLORS["muted"],
                                     font=(FONT, 9))
        self.status_label.pack(side="left")
        tk.Label(footer, text="Produit du Québec · open source", bg=COLORS["background"],
                 fg=COLORS["muted"], font=(FONT, 9)).pack(side="right")

    @staticmethod
    def _button(parent, text, command):
        return RoundButton(parent, text, command, fill=COLORS["surface_alt"], outline=COLORS["border"],
                           fg=COLORS["accent_light"], hover_fill=COLORS["border"],
                           hover_fg=COLORS["text"], font=(FONT, 9), padx=14, pady=8, radius=14)

    @staticmethod
    def _tile(parent, text, command):
        return RoundButton(parent, text, command, font=(FONT, 10, "bold"), padx=16, pady=10,
                           radius=18)

    # --- Messages ----------------------------------------------------------------

    TITLES = {"user": "Toi", "claude": "Claude", "ollama": "Ollama (IA locale)",
              "regles": "Règles hors ligne", "hybride": "IA hybride", "system": "ios-ia",
              "error": "Attention", "inconnu": "IA"}

    def append_message(self, kind: str, message: str, animate: bool = False) -> None:
        title = self.TITLES.get(kind, "IA")
        self.history.append((kind, title, message.strip()))
        self.conversation.add(kind, title, message.strip(), animate, self.root)

    def _welcome(self) -> None:
        self.append_message(
            "system",
            "Bienvenue dans ios-ia. Écris ce que tu veux, ou clique sur un pouvoir. "
            "Les actions sensibles te demandent toujours ton autorisation.",
        )

    def set_brain(self, name: str | None) -> None:
        label, color = brain_style(name)
        self.brain_label.configure(text=f"● {label}", fg=color)

    def _show_mode(self) -> None:
        try:
            execute = self.agent.service.state().get("execute")
        except Exception:  # noqa: BLE001 - service fermé
            execute = False
        self.status_label.configure(
            text="Mode réel · confirmation avant chaque action sensible" if execute
            else "Mode simulation · ajoute --execute pour les actions réelles"
        )

    # --- Envoi à l'IA et boutons rapides ---------------------------------------

    def _on_return(self, event):
        if event.state & 0x0001:  # Maj+Entrée : nouvelle ligne.
            return None
        self.send_current()
        return "break"

    def send_current(self) -> None:
        if self.pending:
            self.cancel_work()
            return
        if isinstance(self.input, tk.Text):
            text = self.input.get("1.0", "end-1c").strip()
        else:
            text = self.input.get().strip()
        if text and not self.pending:
            if isinstance(self.input, tk.Text):
                self.input.delete("1.0", "end")
            else:
                self.input.delete(0, "end")
            self.ask(text)

    def ask(self, text: str) -> None:
        if self.pending:
            return
        self.set_chat(True)
        shown = text
        if self.attached:
            names = ", ".join(f"{item['name']} ({item['kind']})" for item in self.attached)
            shown = f"{text}\n📎 {names}"
            text = f"{text}\n[Fichiers joints dans Mon espace : {names}]"
            self.attached = []
            self._update_plus()
        self.append_message("user", shown)
        self._start("L’IA prépare une réponse…")
        threading.Thread(target=self._worker, args=(text,), daemon=True).start()

    def undo_last(self) -> None:
        """Le lien « ↩️ Annuler cette action » : remettre les fichiers comme avant (avec ta permission)."""
        self.run_action("undo_magic", {}, "Annuler")

    def run_action(self, action: str, arguments: dict, label: str | None = None) -> None:
        """Bouton rapide : action précise envoyée au service, sans passer par l'IA."""

        if self.pending:
            return
        self.set_chat(True)
        self.append_message("user", label or next(
            (name for name, act, _ in QUICK_ACTIONS if act == action), action))
        self._start("ios-ia s'en occupe…")
        request = ActionRequest(action, dict(arguments))
        threading.Thread(target=self._action_worker, args=(request,), daemon=True).start()

    SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def _start(self, status: str) -> None:
        import time as _time

        self.pending = True
        self.work_token = getattr(self, "work_token", 0) + 1
        self.work_started = _time.monotonic()
        self.work_status = status
        self.send_button.configure(text="Arrêter")
        self._animate_work(self.work_token, 0)

    def _animate_work(self, token: int, frame: int) -> None:
        """ios-ia travaille : un petit moulin, le cerveau et les secondes qui passent."""
        import time as _time

        if self.closed or not self.pending or token != self.work_token:
            return
        seconds = int(_time.monotonic() - self.work_started)
        brain = {"claude": "Claude", "ollama": "IA locale", "regles": "règles"}.get(
            brain_from_agent(self.agent), "IA")
        from .magie import read_progress

        step = read_progress()
        if step:
            text = (f"{self.SPINNER[frame % len(self.SPINNER)]}  Étape {step.get('etape')}/{step.get('total')} · "
                    f"$ {str(step.get('commande', ''))[:70]} · {seconds} s   ·   « Arrêter » coupe la commande")
            try:
                self.status_label.configure(text=text)
            except (tk.TclError, AttributeError):
                pass
            self.root.after(120, self._animate_work, token, frame + 1)
            return
        text = f"{self.SPINNER[frame % len(self.SPINNER)]}  ios-ia réfléchit · {brain} · {seconds} s"
        if seconds >= 8:
            text += "   ·   « Arrêter » pour annuler (rien ne sera fait)"
        try:
            self.status_label.configure(text=text)
        except (tk.TclError, AttributeError):
            pass
        self.root.after(120, self._animate_work, token, frame + 1)

    def cancel_work(self) -> None:
        """Sécurité : arrêter une réponse trop longue, ou COUPER une commande en marche."""
        if not self.pending:
            return
        from . import magie

        running = magie.request_stop()   # le service coupe la commande en cours et saute la suite
        self.work_token += 1
        self.pending = False
        self.send_button.configure(text="Envoyer")
        self._show_mode()
        if running:
            self.append_message("system", "■ Arrêté : la commande en cours a été coupée et les étapes suivantes "
                                          "ne seront pas faites. Ce qui était déjà fini reste fait (voir le journal).")
        else:
            magie.clear_progress()
            self.append_message("system", "Arrêté : rien n'a été fait.")

    def _still_wanted(self, token: int):
        return lambda: token == self.work_token and self.pending

    def _worker(self, text: str) -> None:
        token = self.work_token
        try:
            result = self.agent.handle(text, confirm=self._confirm_from_worker,
                                       should_continue=self._still_wanted(token))
        except Exception as exc:  # noqa: BLE001 - l'interface reste utilisable
            result = ActionResult(False, f"Erreur inattendue : {exc}")
        self.ui_queue.put(("result", result, None, token))

    def _action_worker(self, request: ActionRequest) -> None:
        token = self.work_token
        try:
            result = self.agent.service.dispatch(request, confirm=self._confirm_from_worker,
                                                 brain="bouton")
        except Exception as exc:  # noqa: BLE001
            result = ActionResult(False, f"Erreur inattendue : {exc}")
        self.ui_queue.put(("result", result, request, token))

    def _process_ui_queue(self) -> None:
        while True:
            try:
                item = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            if item[0] == "result":
                if len(item) > 3 and item[3] != getattr(self, "work_token", 0):
                    continue            # réponse d'un travail arrêté : on l'ignore
                self._finish(item[1], item[2])
            elif item[0] == "remote_question":
                if getattr(self, "island", None) is not None:
                    self.island.expand()
                    self.island.bring_front()
                else:
                    self.bring_to_front()
                if item[1] and item[1] != instance.OPEN:
                    if self.pending:
                        self.append_message("system", "Je finis ma réponse, puis repose-moi ta question.")
                    else:
                        self.ask(item[1])
            elif item[0] == "launch_error":
                self.set_chat(True)
                self.append_message("error", item[1])
            elif item[0] == "windows":
                if item[1] != self.open_windows:
                    self.open_windows = item[1]
                    if self.edge is not None:
                        try:
                            self._place_edge(self.desk.winfo_width(), self.desk.winfo_height())
                        except tk.TclError:
                            pass
            elif item[0] == "alert":
                self.show_alert(item[1])
            elif item[0] == "stats":
                self.stats_text = item[1]
                for canvas in (getattr(self, "desk", None), getattr(self, "hero", None)):
                    try:
                        canvas.itemconfigure("stats", text=item[1])
                    except (tk.TclError, AttributeError):
                        pass
            elif item[0] == "confirm":
                _, request, answer, finished = item
                try:
                    answer.append(ActionConfirmDialog(self.root, request).result)
                finally:
                    finished.set()
        if not self.closed:
            self.root.after(80, self._process_ui_queue)

    def _confirm_from_worker(self, request: ActionRequest) -> bool:
        finished = threading.Event()
        answer: list = []
        self.ui_queue.put(("confirm", request, answer, finished))
        while not finished.wait(0.1):
            if self.closed:
                return False
        return bool(answer and answer[0])

    def _finish(self, result: ActionResult, request: ActionRequest | None) -> None:
        if self.closed:
            return
        self.pending = False
        self.send_button.configure(text="Envoyer")
        if request is None:
            brain = "regles" if result.warning else brain_from_agent(self.agent)
            self.set_brain(brain)
            if result.warning:
                self.append_message("system", f"Passage en mode secours : {result.warning}")
            kind = brain if result.ok else "error"
        else:
            kind = "system" if result.ok else "error"
        self.append_message(kind, result.message, animate=True)
        self._show_mode()
        self.refresh_journal()
        if result.ok and "theme" in result.data:
            self.apply_theme(result.data["theme"])
        if result.ok and "wallpaper" in result.data and not result.data.get("simulated"):
            self._follow_wallpaper(request)

    # --- Thème, fonds et images en direct ---------------------------------------

    def apply_theme(self, theme: str) -> None:
        apply_user_theme(theme)
        self.build()

    def _follow_wallpaper(self, request: ActionRequest | None) -> None:
        """La bannière suit le fond d'écran choisi avec un bouton."""

        if request is None:
            return
        if "perso" in request.arguments:
            self.prefs.update(banniere_perso=request.arguments["perso"])
        elif "name" in request.arguments:
            self.prefs.pop("banniere_perso", None)
            found = builtin_wallpaper(str(request.arguments["name"]))
            if found:
                self.prefs["banniere"] = found.stem
        save_interface_prefs(self.prefs)
        self._redraw()

    def _redraw(self) -> None:
        if self.mode == "bureau":
            self._draw_desktop()
        else:
            self._draw_hero()

    def routines_menu(self) -> None:
        """Une phrase, plusieurs pouvoirs : « mode travail », « mode jeu »…"""
        from . import routines

        menu = self._menu()
        menu.add_command(label="Une routine = plusieurs pouvoirs, une seule permission", state="disabled")
        for key, routine in routines.load_routines().items():
            label = f"   Mode {key}" + (f" — {routine.get('description')}" if routine.get("description") else "")
            menu.add_command(label=label[:90], command=lambda k=key: self.run_action(
                "run_routine", {"name": k}, f"Mode {k}"))
        menu.add_separator()
        menu.add_command(label="   Modifier mes routines (routines.json)…", command=self._edit_routines)
        self._popup(menu)

    def _edit_routines(self) -> None:
        from . import routines

        path = routines.routines_path()
        routines.load_routines()            # crée le fichier avec les exemples s'il manque
        error = espace.open_path(path)
        self.set_chat(True)
        self.append_message("error" if error else "system", error or
                            f"Tes routines sont dans {path}. Chaque étape est un pouvoir d'ios-ia ; "
                            "ta permission est demandée une fois pour toute la routine.")

    def theme_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=0, bg=COLORS["surface"], fg=COLORS["text"],
                       activebackground=COLORS["accent"], activeforeground="#160B02")
        for name, colors in THEMES.items():
            menu.add_command(label=f"■  {name}", foreground="#{:02X}{:02X}{:02X}".format(*colors["accent"]),
                             command=lambda n=name: self.run_action("set_theme", {"theme": n},
                                                                    f"Thème {n}"))
        self._popup(menu)

    def wallpaper_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=0, bg=COLORS["surface"], fg=COLORS["text"],
                       activebackground=COLORS["accent"], activeforeground="#160B02")
        menu.add_command(label="Fonds LexOS", state="disabled")
        for name, description in BUILTIN_WALLPAPERS.items():
            menu.add_command(label=f"   {description}",
                             command=lambda n=name: self.run_action("set_wallpaper", {"name": n},
                                                                    f"Fond d'écran {n}"))
        personal = list_personal_wallpapers()
        menu.add_separator()
        menu.add_command(label="Mes fonds", state="disabled")
        if not personal:
            menu.add_command(label="   (aucune image : « ＋ Ajouter une image »)", state="disabled")
        for path in personal:
            menu.add_command(label=f"   {path.stem}",
                             command=lambda p=path.name: self.run_action("set_wallpaper", {"perso": p},
                                                                         f"Fond d'écran {p}"))
        self._popup(menu)

    def _popup(self, menu) -> None:
        x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    # --- Mon espace et Connexions -------------------------------------------------

    def _menu(self):
        return tk.Menu(self.root, tearoff=0, bg=COLORS["surface"], fg=COLORS["text"],
                       activebackground=COLORS["accent"], activeforeground="#160B02")

    def _update_plus(self) -> None:
        count = len(self.attached)
        try:
            self.plus_button.configure(text=f"📎 {count}" if count else "＋")
        except (tk.TclError, AttributeError):
            pass

    def _menu_fluide(self, entrees) -> None:
        """Ouvre un menu fluide (icônes + écriture lettre par lettre) près de la souris."""

        if getattr(self, "_menu_ouvert", None) is not None:
            self._menu_ouvert.fermer_tout()
        menu = menu_fluide.MenuFluide(self.root, entrees, COLORS, FONT,
                                      animer=self.prefs.get("animations", True))
        self._menu_ouvert = menu
        menu.ouvrir(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def _plus_entrees(self) -> list:
        mf = menu_fluide
        entrees = [
            mf.commande("Ajouter des fichiers (images, vidéos, musique, documents)…", self.add_files, "fichiers"),
            mf.cascade("Mon espace", self._espace_entrees, "espace"),
            mf.cascade("Connexions", self._connexions_entrees, "connexions"),
        ]
        if self.attached:
            entrees += [mf.separateur(),
                        mf.commande("Retirer les fichiers joints", self._clear_attached, "retirer")]
        return entrees

    def plus_menu(self) -> None:
        self._menu_fluide(self._plus_entrees())

    def _clear_attached(self) -> None:
        self.attached = []
        self._update_plus()

    def add_files(self) -> None:
        """Tu choisis tes fichiers ; ios-ia en garde une copie dans Mon espace."""

        if filedialog is None:
            return
        chosen = filedialog.askopenfilenames(
            parent=self.root, title="Ajouter à Mon espace",
            filetypes=[("Images, vidéos, musique, documents",
                        "*.png *.jpg *.jpeg *.webp *.gif *.mp4 *.mkv *.webm *.mov *.mp3 *.ogg *.flac "
                        "*.wav *.pdf *.txt *.md *.odt *.docx *.xlsx *.csv"),
                       ("Tous les fichiers", "*.*")],
        )
        added = []
        for path in chosen or ():
            try:
                copy = espace.add_to_espace(Path(path))
            except (ValueError, OSError) as exc:
                self.append_message("error", f"Fichier refusé : {exc}")
                continue
            item = {"name": copy.name, "kind": espace.kind_of(copy)}
            self.attached.append(item)
            added.append(f"{item['name']} ({item['kind']})")
        if added:
            self._update_plus()
            self.set_chat(True)
            self.append_message(
                "system",
                "Ajouté à Mon espace : " + ", ".join(added) + ".\nC'est joint à ton prochain message "
                "(l'IA voit le nom, pas le contenu). Ex. : « ouvre-le », « mets-la en fond ».",
            )

    def espace_menu(self) -> None:
        self._menu_fluide(self._espace_entrees())

    def _espace_entrees(self) -> list:
        mf = menu_fluide
        entrees = [mf.commande("Ajouter des fichiers…", self.add_files, "plus")]
        items = espace.list_espace()
        if items:
            entrees.append(mf.separateur())
        for item in items[:40]:
            name = item["name"]
            sous = [
                mf.commande("Ouvrir", lambda n=name: self.run_action(
                    "open_espace", {"name": n}, f"Ouvrir {n}"), "ouvrir"),
                mf.commande("Joindre à mon message", lambda i=item: self._attach(i), "joindre"),
            ]
            if item["kind"] == "image":
                sous.append(mf.commande("Mettre en fond d'écran",
                                        lambda n=name: self._espace_wallpaper(n), "fond"))
            sous += [mf.separateur(),
                     mf.commande("Retirer de Mon espace", lambda n=name: self._espace_remove(n), "retirer")]
            entrees.append(mf.cascade(name, sous, menu_fluide.ICONES_PAR_GENRE.get(item["kind"], "")))
        return entrees

    def _espace_submenu(self, parent):
        return menu_fluide.vers_menu_tk(parent or self.root, self._espace_entrees(), COLORS)

    def _attach(self, item: dict) -> None:
        if all(existing["name"] != item["name"] for existing in self.attached):
            self.attached.append({"name": item["name"], "kind": item["kind"]})
        self._update_plus()
        self.input.focus_set()

    def _espace_wallpaper(self, name: str) -> None:
        item = espace.espace_item(name)
        if item is None:
            return
        try:
            added = add_personal_wallpaper(item)
        except (ValueError, OSError) as exc:
            self.append_message("error", f"Image refusée : {exc}")
            return
        self.run_action("set_wallpaper", {"perso": added.name}, f"Mettre {name} en fond d'écran")

    def _espace_remove(self, name: str) -> None:
        if espace.remove_from_espace(name):
            self.attached = [item for item in self.attached if item["name"] != name]
            self._update_plus()
            self.append_message("system", f"{name} est retiré de Mon espace.")

    def connexions_menu(self) -> None:
        self._menu_fluide(self._connexions_entrees())

    def _connexions_entrees(self) -> list:
        mf = menu_fluide
        connexions = espace.list_connexions()
        entrees = [mf.commande(c["nom"], lambda c=c: self.run_action(
            "use_connexion", {"name": c["id"]}, f"Lancer {c['nom']}"), "eclair") for c in connexions]
        if connexions:
            entrees.append(mf.separateur())
        entrees.append(mf.commande("Brancher une application…", self.add_connexion, "plus"))
        if connexions:
            entrees.append(mf.cascade("Débrancher", [
                mf.commande(c["nom"], lambda c=c: self._remove_connexion(c), "debrancher")
                for c in connexions], "debrancher"))
        return entrees

    def _connexions_submenu(self, parent):
        return menu_fluide.vers_menu_tk(parent or self.root, self._connexions_entrees(), COLORS)

    def add_connexion(self) -> None:
        if filedialog is None or simpledialog is None:
            return
        program = filedialog.askopenfilename(parent=self.root, title="Choisis le programme à brancher")
        if not program:
            return
        name = simpledialog.askstring("Nouvelle connexion", "Nom de la connexion (ex. : Studio, Mon jeu) :",
                                      parent=self.root, initialvalue=Path(program).stem)
        if not name:
            return
        try:
            connexion = espace.add_connexion(name, program)
        except (ValueError, OSError) as exc:
            self.append_message("error", f"Connexion refusée : {exc}")
            return
        self.set_chat(True)
        self.append_message("system", f"Connexion « {connexion['nom']} » branchée. Dis « lance ma connexion "
                                      f"{connexion['nom']} » ou choisis-la dans Connexions ; ta permission "
                                      "sera demandée à chaque fois.")

    def _remove_connexion(self, connexion: dict) -> None:
        if espace.remove_connexion(connexion["id"]):
            self.append_message("system", f"Connexion « {connexion['nom']} » débranchée.")

    def add_image(self) -> None:
        """La personne choisit elle-même une image ; ios-ia en garde une copie."""

        if filedialog is None:
            return
        chosen = filedialog.askopenfilename(
            parent=self.root, title="Choisis une image pour « Mes fonds »",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Tous les fichiers", "*.*")],
        )
        if not chosen:
            return
        try:
            added = add_personal_wallpaper(Path(chosen))
        except (ValueError, OSError) as exc:
            self.append_message("error", f"Image refusée : {exc}")
            return
        self.append_message(
            "system",
            f"Image ajoutée à « Mes fonds » : {added.name}. Choisis-la dans « Fond d'écran ▾ » "
            "pour en faire ton fond (ta permission sera demandée).",
        )

    # --- Journal, permissions, barre --------------------------------------------

    def refresh_journal(self) -> None:
        if self.journal is None:
            return
        try:
            events = self.agent.service.recent_actions(20)
        except Exception:  # noqa: BLE001
            events = []
        for item in self.journal.get_children():
            self.journal.delete(item)
        for row in journal_rows(events):
            action = row["action"] + (f" · {row['detail']}" if row["detail"] else "")
            self.journal.insert("", "end", values=(row["time"], action, row["status"], row["brain"]))

    def new_conversation(self) -> None:
        if self.pending:
            return
        self.agent.reset()
        self.history.clear()
        self.conversation.clear()
        self.append_message("system", "Nouvelle conversation. Le contexte a été effacé.")
        self.set_brain(brain_from_agent(self.agent))

    def show_permissions(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("Permissions — ios-ia")
        window.configure(bg=COLORS["surface"], padx=24, pady=22)
        window.resizable(False, False)
        tk.Label(window, text="Permissions par action", bg=COLORS["surface"], fg=COLORS["accent"],
                 font=(FONT, 14, "bold")).pack(anchor="w", pady=(0, 14))
        labels = {"allow": "Autorisée", "confirm": "Confirmation requise", "deny": "Refusée"}
        for action, permission in self.agent.service.permissions().items():
            row = tk.Frame(window, bg=COLORS["surface"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=action, bg=COLORS["surface"], fg=COLORS["text"], width=24,
                     anchor="w", font=(FONT, 10)).pack(side="left")
            tk.Label(row, text=labels.get(permission, permission), bg=COLORS["surface"],
                     fg=COLORS["accent_light"], anchor="w", font=(FONT, 10)).pack(side="left")
        self._button(window, "Fermer", window.destroy).pack(anchor="e", pady=(16, 0))

    def show_settings(self) -> None:
        """Réglages de l'interface : barre en haut ou en bas, prénom affiché."""

        window = tk.Toplevel(self.root)
        window.title("Réglages — ios-ia")
        window.configure(bg=COLORS["surface"], padx=26, pady=22)
        window.resizable(False, False)
        tk.Label(window, text="Réglages de l'interface", bg=COLORS["surface"], fg=COLORS["accent"],
                 font=(FONT, 14, "bold")).pack(anchor="w", pady=(0, 16))

        tk.Label(window, text="Mode d'affichage", bg=COLORS["surface"], fg=COLORS["text"],
                 font=(FONT, 11, "bold")).pack(anchor="w")
        mode = tk.StringVar(value=self.mode)
        mode_row = tk.Frame(window, bg=COLORS["surface"])
        mode_row.pack(anchor="w", pady=(4, 14))
        for value, label in (("fenetre", "Fenêtre d'application"), ("bureau", "Bureau plein écran")):
            tk.Radiobutton(mode_row, text=label, value=value, variable=mode, bg=COLORS["surface"],
                           fg=COLORS["text"], selectcolor=COLORS["surface_alt"],
                           activebackground=COLORS["surface"], activeforeground=COLORS["accent_light"],
                           font=(FONT, 10)).pack(side="left", padx=(0, 16))

        tk.Label(window, text="Dock du bureau", bg=COLORS["surface"], fg=COLORS["text"],
                 font=(FONT, 11, "bold")).pack(anchor="w")
        dock_style = tk.StringVar(value=self.prefs.get("dock_style", "bords"))
        dock_row = tk.Frame(window, bg=COLORS["surface"])
        dock_row.pack(anchor="w", pady=(4, 14))
        for value, label in (("bords", "Favoris à gauche + apps ouvertes à droite"), ("bas", "En bas")):
            tk.Radiobutton(dock_row, text=label, value=value, variable=dock_style, bg=COLORS["surface"],
                           fg=COLORS["text"], selectcolor=COLORS["surface_alt"],
                           activebackground=COLORS["surface"], activeforeground=COLORS["accent_light"],
                           font=(FONT, 10)).pack(side="left", padx=(0, 16))
        self._dock_style_var = dock_style

        tk.Label(window, text="Barre ios-ia", bg=COLORS["surface"], fg=COLORS["text"],
                 font=(FONT, 11, "bold")).pack(anchor="w")
        position = tk.StringVar(value=self.prefs.get("barre_position", "haut"))
        row = tk.Frame(window, bg=COLORS["surface"])
        row.pack(anchor="w", pady=(4, 14))
        for value, label in (("haut", "En haut du bureau"), ("bas", "En bas du bureau")):
            tk.Radiobutton(row, text=label, value=value, variable=position, bg=COLORS["surface"],
                           fg=COLORS["text"], selectcolor=COLORS["surface_alt"],
                           activebackground=COLORS["surface"], activeforeground=COLORS["accent_light"],
                           font=(FONT, 10)).pack(side="left", padx=(0, 16))

        tk.Label(window, text="Mode magique ✨", bg=COLORS["surface"], fg=COLORS["text"],
                 font=(FONT, 11, "bold")).pack(anchor="w")
        magic = tk.BooleanVar(value=_magic_enabled())
        tk.Checkbutton(window, text="Claude peut proposer de vraies commandes (tu valides chacune)",
                       variable=magic, bg=COLORS["surface"], fg=COLORS["text"],
                       selectcolor=COLORS["surface_alt"], activebackground=COLORS["surface"],
                       activeforeground=COLORS["accent_light"], font=(FONT, 10)).pack(anchor="w", pady=(4, 0))
        tk.Label(window, text="Seulement avec le cerveau Claude. L'IA locale garde ses pouvoirs connus.\n"
                              "🟢 🟠 → tape « oui » · 🔴 dangereuse → tape « OUI » · ⛔ jamais.",
                 bg=COLORS["surface"], fg=COLORS["muted"], font=(FONT, 9), justify="left").pack(anchor="w", pady=(2, 14))

        tk.Label(window, text="Ton prénom (salutation)", bg=COLORS["surface"], fg=COLORS["text"],
                 font=(FONT, 11, "bold")).pack(anchor="w")
        name = tk.Entry(window, bg=COLORS["surface_alt"], fg=COLORS["accent_light"], relief="flat",
                        insertbackground=COLORS["accent"], font=(FONT, 11), width=28)
        name.insert(0, self.prefs.get("nom", ""))
        name.pack(anchor="w", pady=(4, 18), ipady=4)

        def save() -> None:
            self.prefs["barre_position"] = position.get()
            self.prefs["nom"] = name.get().strip()[:30]
            save_interface_prefs(self.prefs)
            new_mode = mode.get()
            old_style = self.prefs.get("dock_style", "bords")
            self.prefs["dock_style"] = self._dock_style_var.get()
            save_interface_prefs(self.prefs)
            if magic.get() != _magic_enabled():
                try:
                    from .permissions import PermissionPolicy
                    PermissionPolicy.add_missing_defaults()
                    PermissionPolicy.set_permission("run_command", "confirm" if magic.get() else "deny")
                except (OSError, ValueError) as exc:
                    from tkinter import messagebox
                    messagebox.showerror("ios-ia", f"Impossible de changer le mode magique : {exc}", parent=window)
            window.destroy()
            if new_mode != self.mode or (self.mode == "bureau" and old_style != self.prefs["dock_style"]):
                self.mode = new_mode
                self.switch_mode(new_mode)
            else:
                self._redraw()

        buttons = tk.Frame(window, bg=COLORS["surface"])
        buttons.pack(fill="x")
        self._button(buttons, "Annuler", window.destroy).pack(side="left")
        RoundButton(buttons, "Enregistrer", save, fill=COLORS["accent"], outline=COLORS["accent"],
                    fg="#160B02", hover_fill=COLORS["accent_light"], hover_fg="#160B02").pack(side="right")

    def open_bar(self) -> None:
        CenterBar(self)

    def close(self) -> None:
        self.closed = True
        try:
            self.agent.close()
        finally:
            self.root.destroy()


class AppGrid:
    """Toutes les applications, comme « Afficher les applications » d'Ubuntu : recherche + grille."""

    COLUMNS = 7

    def __init__(self, app) -> None:
        self.app = app
        desk = app.desk
        self.frame = tk.Frame(desk, bg="#070605")
        self.frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.frame.bind("<Escape>", lambda e: self.close())
        top = tk.Frame(self.frame, bg="#070605")
        top.pack(fill="x", pady=(40, 20))
        self.search = tk.Entry(top, bg="#0B0806", fg=COLORS["accent_light"], insertbackground=COLORS["accent"],
                               relief="flat", font=(FONT, 15), justify="center", width=36,
                               highlightthickness=2, highlightbackground=COLORS["accent"],
                               highlightcolor=COLORS["accent"])
        self.search.pack(ipady=8)
        self.search.bind("<KeyRelease>", lambda e: self.fill())
        self.search.bind("<Escape>", lambda e: self.close())
        app._button(top, "✕ Fermer", self.close).pack(pady=(10, 0))
        tk.Label(self.frame, text="Clic : ouvrir · clic droit : épingler au dock", bg="#070605",
                 fg=COLORS["muted"], font=(FONT, 9)).pack()
        self.canvas = tk.Canvas(self.frame, bg="#070605", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=60, pady=20)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))
        self.photos: list = []
        self.apps = lanceur.list_apps()
        self.frame.after(50, self.fill)
        self.search.focus_set()

    def fill(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        self.photos = []
        query = self.search.get().strip().lower()
        apps = [a for a in self.apps if query in a.name.lower()] if query else self.apps
        width = max(canvas.winfo_width(), 700)
        cell_w, cell_h = width // self.COLUMNS, 132
        for index, item in enumerate(apps):
            row, column = divmod(index, self.COLUMNS)
            x, y = column * cell_w + cell_w // 2, row * cell_h + 50
            picture = self.app._app_picture(item, 72) or gui_docks.letter_tile(item.name[:1].upper(), 72)
            photo = ImageTk.PhotoImage(picture.convert("RGBA").resize((72, 72)))
            self.photos.append(photo)
            tag = f"app-{index}"
            canvas.create_image(x, y, image=photo, tags=tag)
            canvas.create_text(x, y + 52, text=item.name[:22], fill=COLORS["text"], font=(FONT, 10),
                               width=cell_w - 10, tags=tag)
            canvas.tag_bind(tag, "<Button-1>", lambda e, a=item: (self.app._launch(a), self.close()))
            canvas.tag_bind(tag, "<Button-3>", lambda e, a=item: self.app._pin(a))
            canvas.tag_bind(tag, "<Enter>", lambda e: canvas.configure(cursor="hand2"))
            canvas.tag_bind(tag, "<Leave>", lambda e: canvas.configure(cursor=""))
        if not apps:
            canvas.create_text(width // 2, 60, text="Aucune application trouvée.", fill=COLORS["muted"],
                               font=(FONT, 12))
        rows = (len(apps) + self.COLUMNS - 1) // self.COLUMNS
        canvas.configure(scrollregion=(0, 0, width, rows * cell_h + 40))

    def close(self) -> None:
        self.frame.destroy()


class AgendaWindow:
    """L'agenda de LexOS Gamer, dans ios-ia : même fichier, mêmes événements."""

    def __init__(self, app) -> None:
        self.app = app
        today = agenda.date.today()
        self.year, self.month, self.selected = today.year, today.month, today
        self.window = tk.Toplevel(app.root)
        self.window.title("Agenda — ios-ia")
        self.window.configure(bg=COLORS["surface"], padx=18, pady=14)
        self.window.grid_columnconfigure(0, weight=0)
        self.window.grid_columnconfigure(1, weight=1)
        self.window.grid_rowconfigure(1, weight=1)

        head = tk.Frame(self.window, bg=COLORS["surface"])
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        app._button(head, "◀", lambda: self.move(-1)).pack(side="left")
        self.title = tk.Label(head, text="", bg=COLORS["surface"], fg=COLORS["accent"],
                              font=(FONT, 15, "bold"), width=16)
        self.title.pack(side="left", padx=8)
        app._button(head, "▶", lambda: self.move(1)).pack(side="left")
        app._button(head, "Aujourd'hui", self.go_today).pack(side="left", padx=(10, 0))

        self.grid = tk.Frame(self.window, bg=COLORS["surface"])
        self.grid.grid(row=1, column=0, sticky="n")

        right = tk.Frame(self.window, bg=COLORS["surface_alt"], padx=14, pady=12)
        right.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=(18, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(3, weight=1)
        self.day_title = tk.Label(right, text="", bg=COLORS["surface_alt"], fg=COLORS["text"],
                                  font=(FONT, 12, "bold"), anchor="w")
        self.day_title.grid(row=0, column=0, sticky="ew")
        # Le formulaire est EN HAUT : il reste visible même si Windows agrandit le texte.
        form = tk.Frame(right, bg=COLORS["surface_alt"])
        form.grid(row=1, column=0, sticky="ew", pady=(8, 4))
        self.events = tk.Frame(right, bg=COLORS["surface_alt"])
        self.events.grid(row=3, column=0, sticky="nsew", pady=8)
        tk.Label(form, text="Heure", bg=COLORS["surface_alt"], fg=COLORS["accent_light"], font=(FONT, 10, "bold")).grid(
            row=0, column=0, sticky="w")
        tk.Label(form, text="Événement", bg=COLORS["surface_alt"], fg=COLORS["accent_light"], font=(FONT, 10, "bold")).grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        # Cases bien visibles : fond plus clair, contour orange (plus vif quand on écrit dedans).
        entry_style = dict(bg="#24201C", fg=COLORS["text"], relief="flat",
                           insertbackground=COLORS["accent"], insertwidth=2, font=(FONT, 12),
                           highlightthickness=2, highlightbackground="#7A4210",
                           highlightcolor=COLORS["accent"])
        self.hour = tk.Entry(form, width=7, **entry_style)
        self.hour.grid(row=1, column=0, ipady=4)
        self.name = tk.Entry(form, **entry_style)
        self.name.grid(row=1, column=1, sticky="ew", padx=(8, 0), ipady=4)
        form.grid_columnconfigure(1, weight=1)
        self.name.bind("<Return>", lambda e: self.add())
        self.hour.bind("<Return>", lambda e: self.name.focus_set())
        reminders = tk.Frame(form, bg=COLORS["surface_alt"])
        reminders.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        tk.Label(reminders, text="Rappel :", bg=COLORS["surface_alt"], fg=COLORS["muted"],
                 font=(FONT, 9)).pack(side="left")
        self.reminder_vars = {}
        for minutes, label in agenda.REMINDERS:
            var = tk.BooleanVar(value=minutes == 15)
            self.reminder_vars[minutes] = var
            tk.Checkbutton(reminders, text=label, variable=var, bg=COLORS["surface_alt"], fg=COLORS["text"],
                           selectcolor=COLORS["background"], activebackground=COLORS["surface_alt"],
                           font=(FONT, 9)).pack(side="left")
        RoundButton(form, "Ajouter", self.add, fill=COLORS["accent"], outline=COLORS["accent"],
                    fg="#160B02", hover_fill=COLORS["accent_light"], hover_fg="#160B02",
                    font=(FONT, 10, "bold"), padx=16, pady=7, radius=14).grid(
            row=3, column=1, sticky="e", pady=(8, 0))
        self.message = tk.Label(form, text="Heure vide = toute la journée. Ex. : 14h30, 9 h, 2:30 pm",
                                bg=COLORS["surface_alt"], fg=COLORS["muted"], font=(FONT, 9),
                                anchor="w", justify="left", wraplength=300)
        self.message.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))
        tk.Frame(right, bg=COLORS["border"], height=1).grid(row=2, column=0, sticky="ew", pady=(8, 0))
        tk.Label(right, text="Même agenda que LexOS Gamer · clic sur un statut pour le changer",
                 bg=COLORS["surface_alt"], fg=COLORS["muted"], font=(FONT, 8), wraplength=280, justify="left").grid(
            row=4, column=0, sticky="w", pady=(8, 0))
        self.refresh()
        # Taille selon le contenu (et l'agrandissement de Windows), jamais coupée.
        self.window.update_idletasks()
        width = max(820, self.window.winfo_reqwidth())
        height = min(max(560, self.window.winfo_reqheight()), self.window.winfo_screenheight() - 80)
        self.window.minsize(width, min(height, self.window.winfo_reqheight()))
        self.window.geometry(f"{width}x{height}+{max(0, (self.window.winfo_screenwidth() - width) // 2)}+40")
        # Devant la fenêtre ios-ia (même en mode bureau), curseur dans « Événement ».
        self.window.lift()
        try:
            self.window.attributes("-topmost", True)
            self.window.after(400, lambda: self.window.attributes("-topmost", False))
        except tk.TclError:
            pass
        self.window.focus_force()
        self.name.focus_set()

    def move(self, delta: int) -> None:
        self.year, self.month = agenda.mois_voisin(self.year, self.month, delta)
        self.refresh()

    def go_today(self) -> None:
        today = agenda.date.today()
        self.year, self.month, self.selected = today.year, today.month, today
        self.refresh()

    def pick(self, day_number: int) -> None:
        self.selected = agenda.date(self.year, self.month, day_number)
        self.refresh()

    def refresh(self) -> None:
        self.title.configure(text=agenda.titre_mois(self.year, self.month).capitalize())
        for child in self.grid.winfo_children():
            child.destroy()
        for column, name in enumerate(agenda.JOURS_COURTS):
            tk.Label(self.grid, text=name, bg=COLORS["surface"], fg=COLORS["muted"], font=(FONT, 9, "bold"),
                     width=4).grid(row=0, column=column, pady=(0, 4))
        busy = agenda.days_with_events(self.year, self.month)
        today = agenda.date.today()
        for row, week in enumerate(agenda.semaines(self.year, self.month), start=1):
            for column, number in enumerate(week):
                if not number:
                    continue
                current = agenda.date(self.year, self.month, number)
                selected = current == self.selected
                fill = COLORS["accent"] if selected else (COLORS["surface_alt"] if current == today else
                                                          COLORS["surface"])
                fg = "#160B02" if selected else (COLORS["accent_light"] if number in busy else COLORS["text"])
                text = f"{number}•" if number in busy and not selected else str(number)
                RoundButton(self.grid, text, lambda n=number: self.pick(n), fill=fill,
                            outline=COLORS["accent"] if current == today else COLORS["border"], fg=fg,
                            font=(FONT, 10, "bold" if number in busy else "normal"), padx=10, pady=8,
                            radius=10).grid(row=row, column=column, padx=2, pady=2)
        self.day_title.configure(text=agenda.date_longue(self.selected).capitalize())
        for child in self.events.winfo_children():
            child.destroy()
        items = agenda.on_day(self.selected)
        if not items:
            tk.Label(self.events, text="Rien de prévu.", bg=COLORS["surface_alt"], fg=COLORS["muted"],
                     font=(FONT, 10)).pack(anchor="w")
        for item in items:
            row = tk.Frame(self.events, bg=COLORS["surface_alt"])
            row.pack(fill="x", pady=2)
            tk.Label(row, text=item.get("time") or "journée", width=8, anchor="w", bg=COLORS["surface_alt"],
                     fg=COLORS["accent"], font=(FONT, 10, "bold")).pack(side="left")
            tk.Button(row, text="✕", command=lambda i=item: self.remove(i), relief="flat",
                      bg=COLORS["surface_alt"], fg=COLORS["muted"], bd=0,
                      activebackground=COLORS["surface_alt"]).pack(side="right")
            tk.Button(row, text=agenda.status_label(item.get("done")), relief="flat",
                      command=lambda i=item: self.cycle(i), bg=COLORS["surface"], fg=COLORS["accent_light"],
                      font=(FONT, 9), bd=0, padx=6).pack(side="right", padx=4)
            tk.Label(row, text=item["title"], anchor="w", justify="left", wraplength=220,
                     bg=COLORS["surface_alt"], fg=COLORS["text"], font=(FONT, 10)).pack(
                side="left", fill="x", expand=True)

    def add(self) -> None:
        reminders = [m for m, var in self.reminder_vars.items() if var.get()]
        try:
            agenda.add(self.selected, self.hour.get(), self.name.get(), reminders)
        except ValueError as exc:
            self.message.configure(text=f"⚠ {exc}", fg=COLORS["danger"])
            return
        self.hour.delete(0, "end")
        self.name.delete(0, "end")
        self.message.configure(text="✔ Ajouté à l'agenda.", fg=COLORS["accent_light"])
        self.refresh()
        self.name.focus_set()

    def cycle(self, item: dict) -> None:
        agenda.cycle_done(item["id"])
        self.refresh()

    def remove(self, item: dict) -> None:
        agenda.remove(item["id"])
        self.refresh()


def ease_out(t: float) -> float:
    """Départ rapide, arrivée douce (cubique) : l'îlot s'ouvre « fluidement »."""
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class IaIsland:
    """L'îlot ios-ia : une pastille en haut au centre de l'écran, sur tous les bureaux.

    Au repos : une petite pastille « ✦ ios-ia » qui respire. Un clic : elle s'élargit
    en douceur, le titre s'écrit, la zone pour écrire apparaît ; la réponse se
    construit sous la question. Échap ou un clic sur la pastille la referme.
    """

    SMALL = (196, 40)
    WIDE = 760
    TITLE = "ios-ia-ilot"
    TOP = 10
    BG = "#0B0806"
    ANIM_MS = 240
    FRAME_MS = 15

    def __init__(self, app: IosIAGui, standalone: bool = False) -> None:
        self.app, self.standalone = app, standalone
        self.window = tk.Toplevel(app.root)
        self.window.title(self.TITLE)
        # ALEX (8 déc.) : l'îlot reste DANS le bureau — sous les fenêtres des applis,
        # pas par-dessus. Sous Linux : fenêtre sans cadre (« splash ») que le
        # gestionnaire de fenêtres range dans la couche du bureau (BELOW), sur tous
        # les bureaux 1 à 4 (STICKY), hors de la barre des tâches.
        self.in_desktop = os.name != "nt"
        if self.in_desktop:
            try:
                self.window.attributes("-type", "splash")
            except tk.TclError:
                self.window.overrideredirect(True)
            self.window.after(400, self._send_to_desktop_layer)
        else:
            # Windows : sans cadre et hors de la barre des tâches, mais PAS toujours
            # au-dessus — comme dans LexOS, l'îlot vit sur le bureau, sous les fenêtres.
            self.window.overrideredirect(True)
            self.window.after(300, self.window.lift)
        self.window.configure(bg=self.BG)
        try:
            self.window.attributes("-transparentcolor", "#010101")   # Windows : coins vraiment ronds
            self.window.configure(bg="#010101")
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.window, bg=self.window.cget("bg"), highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.entry = tk.Entry(self.canvas, bg=self.BG, fg=COLORS["accent_light"], relief="flat",
                              insertbackground=COLORS["accent"], font=(FONT, 15))
        self.entry.bind("<Return>", self._send)
        self.entry.bind("<Escape>", lambda e: self.collapse())
        self.window.bind("<Escape>", lambda e: self.collapse())
        self.canvas.bind("<Button-1>", self._click)
        # Copier-coller à la souris (ALEX, 8 déc.) : clic droit sur la zone d'écriture
        # ou sur la réponse.
        self.entry.bind("<Button-3>", self._entry_menu)
        self.canvas.bind("<Button-3>", self._answer_menu)
        self.expanded = False
        self.size = list(self.SMALL)
        self.title_text = ""
        self.answer_text = ""
        self.answer_kind = "system"
        self.pulse = 0
        self._job = None
        self.pending_alert: dict | None = None
        self.sweep = 0
        self._watch_len = len(app.history)
        self.screen_w = self.window.winfo_screenwidth()
        self._apply_geometry()
        self.draw()
        self._breathe()
        self._watch()

    # --- Couche du bureau --------------------------------------------------------------

    _XLIB_BELOW = (
        "import sys\n"
        "from Xlib import display, X\n"
        "from Xlib.protocol import event\n"
        "d = display.Display(); r = d.screen().root; a = d.intern_atom\n"
        "ids = r.get_full_property(a('_NET_CLIENT_LIST'), X.AnyPropertyType)\n"
        "for w in (ids.value if ids else []):\n"
        "    win = d.create_resource_object('window', w)\n"
        "    try:\n"
        "        nom = win.get_wm_name()\n"
        "    except Exception:\n"
        "        continue\n"
        "    if nom != sys.argv[1]:\n"
        "        continue\n"
        "    for etat in ('_NET_WM_STATE_BELOW', '_NET_WM_STATE_STICKY', '_NET_WM_STATE_SKIP_TASKBAR',"
        " '_NET_WM_STATE_SKIP_PAGER'):\n"
        "        ev = event.ClientMessage(window=win, client_type=a('_NET_WM_STATE'),"
        " data=(32, [1, a(etat), 0, 1, 0]))\n"
        "        r.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)\n"
        "    win.change_property(a('_NET_WM_DESKTOP'), a('CARDINAL'), 32, [0xFFFFFFFF])\n"
        "d.flush()\n"
    )

    def _menu(self):
        return tk.Menu(self.window, tearoff=0, bg=COLORS["surface"], fg=COLORS["text"],
                       activebackground=COLORS["accent"], activeforeground="#160B02")

    def _entry_menu(self, event) -> None:
        menu = self._menu()
        for label, sequence in (("Couper", "<<Cut>>"), ("Copier", "<<Copy>>"), ("Coller", "<<Paste>>")):
            menu.add_command(label=label, command=lambda s=sequence: self.entry.event_generate(s))
        menu.add_separator()
        menu.add_command(label="Tout sélectionner",
                         command=lambda: (self.entry.select_range(0, "end"), self.entry.icursor("end")))
        menu.add_command(label="Coller et envoyer", command=self._paste_and_send)
        self.entry.focus_force()
        menu.tk_popup(event.x_root, event.y_root)

    def _paste_and_send(self) -> None:
        try:
            text = self.window.clipboard_get()
        except tk.TclError:
            return
        self.entry.delete(0, "end")
        self.entry.insert(0, text.strip().replace("\n", " ")[:2000])
        self._send()

    def _answer_menu(self, event) -> None:
        if not self.answer_text:
            return
        menu = self._menu()
        menu.add_command(label="Copier la réponse", command=self._copy_answer)
        menu.tk_popup(event.x_root, event.y_root)

    def _copy_answer(self) -> None:
        self.window.clipboard_clear()
        self.window.clipboard_append(self.answer_text)

    def bring_front(self) -> None:
        """Ctrl+Alt+I : la pastille passe PAR-DESSUS les applis, le temps de lui parler."""
        self.front = True
        try:
            self.window.attributes("-topmost", True)
        except tk.TclError:
            pass
        if self.in_desktop:
            self._wm(["-b", "remove,below"], ["-b", "add,above"])
        self.window.lift()
        self.window.focus_force()
        self.entry.focus_force()

    def back_to_desktop(self) -> None:
        """Refermée : elle retourne vivre sur le bureau, sous les fenêtres."""
        if not getattr(self, "front", False):
            return
        self.front = False
        try:
            self.window.attributes("-topmost", False)
        except tk.TclError:
            pass
        if self.in_desktop:
            self._wm(["-b", "remove,above"], ["-b", "add,below"])

    def _wm(self, *commands) -> None:
        import shutil as _shutil
        import subprocess as _subprocess

        if not _shutil.which("wmctrl"):
            return
        for args in commands:
            try:
                _subprocess.run(["wmctrl", "-r", self.TITLE, *args], capture_output=True, timeout=3, check=False)
            except (OSError, _subprocess.SubprocessError):
                pass

    def _send_to_desktop_layer(self) -> None:
        """Sous les fenêtres des applis, sur tous les bureaux (wmctrl, ou python3-xlib)."""
        import shutil as _shutil
        import subprocess as _subprocess

        try:
            if _shutil.which("wmctrl"):
                for args in (["-b", "add,below,sticky"], ["-b", "add,skip_taskbar,skip_pager"],
                             ["-t", "-1"]):        # -t -1 : sur tous les bureaux (1 à 4)
                    _subprocess.run(["wmctrl", "-r", self.TITLE, *args],
                                    capture_output=True, timeout=3, check=False)
            elif Path("/usr/bin/python3").exists():
                _subprocess.run(["/usr/bin/python3", "-c", self._XLIB_BELOW, self.TITLE],
                                capture_output=True, timeout=5, check=False)
        except (OSError, _subprocess.SubprocessError):
            pass
        self.window.lift()      # au-dessus du fond du bureau, toujours sous les applis

    # --- Géométrie et animation ---------------------------------------------------

    def _apply_geometry(self) -> None:
        w, h = (int(v) for v in self.size)
        self.window.geometry(f"{w}x{h}+{(self.screen_w - w) // 2}+{self.TOP}")

    def _animate_to(self, width: int, height: int, then=None) -> None:
        if self._job is not None:
            self.window.after_cancel(self._job)
        start, goal = list(self.size), (width, height)
        steps = max(1, self.ANIM_MS // self.FRAME_MS)

        def frame(i: int = 1) -> None:
            k = ease_out(i / steps)
            self.size = [start[0] + (goal[0] - start[0]) * k, start[1] + (goal[1] - start[1]) * k]
            self._apply_geometry()
            self.draw()
            if i < steps:
                self._job = self.window.after(self.FRAME_MS, frame, i + 1)
            else:
                self._job = None
                if then:
                    then()

        frame()

    # --- Dessin -------------------------------------------------------------------------

    def _logo(self):
        """Le logo ios-ia (icones/ios-ia-256.png), en petit, net (Pillow)."""
        if getattr(self, "_logo_photo", None) is not None or getattr(self, "_logo_tried", False):
            return getattr(self, "_logo_photo", None)
        self._logo_tried = True
        try:
            from PIL import Image as _Image, ImageTk as _ImageTk

            picture = _Image.open(Path(__file__).with_name("icones") / "ios-ia-petit.png").convert("RGBA")
            self._logo_photo = _ImageTk.PhotoImage(picture.resize((34, 34), _Image.LANCZOS))
        except (ImportError, OSError):
            self._logo_photo = None
        return self._logo_photo

    def _hotspot(self, item, callback) -> None:
        """Zone cliquable retenue par POSITION : l'îlot se redessine toutes les 60 ms
        pendant qu'ios-ia travaille, et un lien attaché à un dessin effacé sous la
        souris ne recevait plus le clic (le bouton « Arrêter » ne marchait pas)."""
        box = self.canvas.bbox(item)
        if box:
            x1, y1, x2, y2 = box
            self.hotspots.append((x1 - 6, y1 - 6, x2 + 6, y2 + 6, callback))

    def draw(self) -> None:
        c = self.canvas
        c.delete("all")
        self.hotspots = []
        w, h = int(self.size[0]), int(self.size[1])
        glow = ("#FF7A00", "#FF8F2A", "#FFA54F", "#FF8F2A")[self.pulse % 4] if not self.app.pending else "#FFB25B"
        if self.pending_alert and not self.expanded:
            glow = ("#FF3B30", "#FF7A00")[self.pulse % 2]      # il y a quelque chose à te dire
        round_rect(c, 1, 1, w - 2, h - 2, min(20, h // 2), fill=self.BG, outline=glow, width=2)
        logo = self._logo()
        if logo is not None:
            c.create_image(25, 20, image=logo)          # le vrai logo ios-ia
        else:
            c.create_oval(14, 11, 32, 29, fill=COLORS["accent"], outline="")
            c.create_text(23, 20, text="ia", fill="#160B02", font=(FONT, 8, "bold"))
        label = "ios-ia"
        if self.app.pending:
            import time as _time
            seconds = int(_time.monotonic() - getattr(self.app, "work_started", _time.monotonic()))
            label = f"ios-ia réfléchit · {seconds} s" if self.expanded or w > 240 else "ios-ia"
            # Un trait de lumière qui fait le tour du bas de la pastille : ios-ia travaille.
            span = max(40, w // 4)
            pos = (self.sweep * 9) % (w + span) - span
            for k, color in enumerate(("#4A2200", "#A04A00", "#FF7A00", "#FFD2A0", "#FF7A00", "#A04A00")):
                x0 = pos + k * span // 6
                c.create_line(max(14, x0), h - 3, min(w - 14, x0 + span // 6), h - 3, fill=color, width=3,
                              capstyle="round")
        c.create_text(46, 20, text=label, anchor="w", fill=COLORS["accent_light"], font=(FONT, 11, "bold"))
        if not self.expanded:
            c.create_text(w - 16, 20, text="!" if self.pending_alert else "✦", anchor="e", fill=glow,
                          font=("DejaVu Sans", 12, "bold"))
            c.itemconfigure("entry", state="hidden")
            return
        if h >= 60:
            # Un fin trait orange sous l'en-tête, qui s'efface vers les bords : propre, futuriste.
            for k, color in enumerate(("#3A1C05", "#7A3A08", "#FF7A00", "#7A3A08", "#3A1C05")):
                x0 = 14 + k * (w - 28) // 5
                c.create_line(x0, 38, x0 + (w - 28) // 5, 38, fill=color, width=1)
        if self.title_text and not self.app.pending:
            c.create_text(118, 20, text=self.title_text, anchor="w", fill=COLORS["muted"], font=(FONT, 10))
        if self.app.pending:
            # Un VRAI bouton, bien visible : il coupe aussi une commande en marche.
            bx2, by1, bx2_w, by2 = w - 12, 6, 112, 34
            hot = ("#FF3B30", "#E0352B")[self.pulse % 2] if self._step() else "#C2410C"
            round_rect(c, bx2 - bx2_w, by1, bx2, by2, 12, fill=hot, outline="#FFD2A0", width=1)
            stop = c.create_text(bx2 - bx2_w // 2, (by1 + by2) // 2, text="■  ARRÊTER", fill="#FFFFFF",
                                 font=(FONT, 10, "bold"))
            self._hotspot(stop, self.app.cancel_work)
        else:
            c.create_text(w - 16, 20, text="Échap ✕", anchor="e", fill=COLORS["muted"], font=(FONT, 8))
        if h >= 96:
            round_rect(c, 14, 42, w - 14, 84, 14, fill="#140D07", outline=COLORS["border"], width=1)
            if not self.entry.get() and self.entry.focus_get() is not self.entry:
                c.create_text(36, 63, text="Écris ou colle ta demande…  (Entrée pour envoyer)", anchor="w",
                              fill=COLORS["muted"], font=(FONT, 11))
            if not c.find_withtag("entry"):
                c.create_window(30, 63, window=self.entry, anchor="w", width=w - 60, height=30, tags="entry")
            else:
                c.coords("entry", 30, 63)
                c.itemconfigure("entry", width=w - 60)
        step = self._step() if self.app.pending else None
        if step and h > 110:
            total = max(1, int(step.get("total", 1)))
            number = min(total, max(1, int(step.get("etape", 1))))
            mark = {"vert": "🟢", "orange": "🟠", "rouge": "🔴"}.get(step.get("couleur"), "•")
            c.create_text(22, 100, text=f"Étape {number} sur {total}  {mark}", anchor="nw",
                          fill=COLORS["accent_light"], font=(FONT, 12, "bold"))
            c.create_text(22, 124, text="$ " + str(step.get("commande", ""))[:110], anchor="nw", width=w - 44,
                          fill=COLORS["text"], font=("DejaVu Sans Mono", 9))
            # Une barre par étape : finies = pleines, en cours = vague lumineuse, à venir = vides.
            gap, x0, y0 = 6, 22, 160
            seg = (w - 44 - gap * (total - 1)) / total
            for k in range(total):
                left = x0 + k * (seg + gap)
                right = left + seg
                if k + 1 < number:
                    c.create_rectangle(left, y0, right, y0 + 8, fill=COLORS["accent"], outline="")
                elif k + 1 == number:
                    c.create_rectangle(left, y0, right, y0 + 8, fill="#2A1606", outline="#7A3A08")
                    span = max(18, seg / 3)
                    pos = left + (self.sweep * 6) % (seg + span) - span
                    c.create_rectangle(max(left, pos), y0, min(right, pos + span), y0 + 8,
                                       fill="#FFB25B", outline="")
                else:
                    c.create_rectangle(left, y0, right, y0 + 8, fill="", outline=COLORS["border"])
        elif self.answer_text and h > 110:
            fill, border, color = bubble_colors(self.answer_kind)
            shown, undoable = split_undo(self.answer_text)
            answer = c.create_text(22, 100, text=shown, anchor="nw", width=w - 44,
                                   fill=COLORS["text"] if self.answer_kind != "error" else color, font=(FONT, 11))
            # Fichiers et dossiers cités : cliquables, comme un lien web.
            y = c.bbox(answer)[3] + 6
            if undoable and y <= h - 34:
                undo = c.create_text(22, y + 2, text=UNDO_LINE + "  (remet tout comme avant)", anchor="nw",
                                     fill="#FFB25B", font=(FONT, 10, "bold underline"))
                self._hotspot(undo, _undo_clicked)
                y = c.bbox(undo)[3] + 6
            for path in self._answer_links():
                if y > h - 34:
                    break
                link = c.create_text(22, y, text=liens.label(path) + "  ↗", anchor="nw", fill=COLORS["accent"],
                                     font=(FONT, 10, "underline"))
                self._hotspot(link, lambda p=path: _open_link(p))
                y = c.bbox(link)[3] + 4
            if self.pending_alert and self.answer_text == self.pending_alert["message"]:
                action = c.create_text(22, h - 12, text=f"→ {self.pending_alert['label']}", anchor="w",
                                       fill=COLORS["accent"], font=(FONT, 10, "bold underline"))
                self._hotspot(action, self._alert_action)
            full = c.create_text(w - 16, h - 12, text="Ouvrir la fenêtre ios-ia ↗", anchor="e",
                                 fill=COLORS["accent"], font=(FONT, 8, "underline"))
            self._hotspot(full, self._open_full)

    def _step(self):
        """L'étape du mode magique en cours (lue au plus 4 fois par seconde)."""
        import time as _time

        now = _time.monotonic()
        if now - getattr(self, "_step_read", 0) > 0.25:
            from .magie import read_progress

            self._step_cache = read_progress()
            self._step_read = now
        return getattr(self, "_step_cache", None)

    def _breathe(self) -> None:
        """La pastille « respire » doucement : on voit qu'ios-ia est là.
        Pendant qu'ios-ia travaille, le trait de lumière tourne vite (60 ms)."""
        try:
            self.pulse += 1
            if self.app.pending:
                self.sweep += 1
                if self._step() and self.expanded and self.size[1] < 180 and not self._job:
                    self._animate_to(self.WIDE, 184)      # assez de place pour l'étape en cours
                if not self._job:
                    self.draw()
                self.window.after(60, self._breathe)
                return
            if not self._job:
                self.draw()
            self.window.after(450, self._breathe)
        except tk.TclError:
            pass

    # --- Ouverture, écriture, réponse -------------------------------------------------

    def _click(self, event) -> None:
        for x1, y1, x2, y2, callback in getattr(self, "hotspots", []):
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                callback()
                return
        if self.app.pending and self.expanded and event.y <= 40:
            return
        if event.y <= 40 and (not self.expanded or event.x < 110 or event.x > self.size[0] - 80):
            self.collapse() if self.expanded else self.expand()

    def alert(self, alert: dict) -> None:
        """La pastille clignote doucement en rouge : un clic montre le message."""
        self.pending_alert = alert
        self.draw()

    def _alert_action(self) -> None:
        alert, self.pending_alert = self.pending_alert, None
        if alert:
            self._watch_len = len(self.app.history) + 1
            self.app.run_action(alert["action"], {}, alert["label"])

    def expand(self) -> None:
        if self.expanded:
            return
        self.expanded = True
        self.title_text = ""
        if self.pending_alert:
            self.answer_kind, self.answer_text = "system", self.pending_alert["message"]
            self._animate_to(self.WIDE, 160, then=self._write_title)
            return
        self._animate_to(self.WIDE, 96, then=self._write_title)

    def _write_title(self) -> None:
        """Le titre s'écrit, puis la zone d'écriture reçoit le curseur."""
        title = "Qu'est-ce que je peux faire pour toi ?"
        steps = typing_steps(title, max_seconds=0.45)

        def step(i: int = 0) -> None:
            if not self.expanded:
                return
            self.title_text = title[: steps[i]]
            self.draw()
            if i + 1 < len(steps):
                self.window.after(16, step, i + 1)

        step()
        self.window.focus_force()
        self.entry.focus_force()

    def collapse(self) -> None:
        if not self.expanded:
            return
        self.expanded = False
        self.back_to_desktop()
        self.pending_alert = None           # vue : on n'insiste pas
        self.answer_text = ""
        self.canvas.delete("entry")
        self._animate_to(*self.SMALL)
        if self.standalone is False:
            return

    def _send(self, _event=None) -> None:
        text = self.entry.get().strip()
        if not text or self.app.pending:
            return
        self.entry.delete(0, "end")
        self._watch_len = len(self.app.history) + 1
        self._typing = getattr(self, "_typing", 0) + 1
        self.answer_kind, self.answer_text = "system", "Je m'en occupe…"
        self._grow_for_answer()
        self.app.ask(text)

    def _answer_links(self):
        full = getattr(self, "_full_answer", "")
        if getattr(self, "_links_for", None) != full:
            self._links_for = full
            self._links_cache = liens.find_paths(full) if full else []
        # Pendant que la réponse « s'écrit », les liens attendent la fin.
        return self._links_cache if self.answer_text == full else []

    def _grow_for_answer(self) -> None:
        self.canvas.update_idletasks()
        probe = self.canvas.create_text(0, -2000, text=self.answer_text, anchor="nw", width=self.WIDE - 44,
                                        font=(FONT, 11))
        x1, y1, x2, y2 = self.canvas.bbox(probe)
        self.canvas.delete(probe)
        self._full_answer = self.answer_text
        extra = 24 * len(self._answer_links()) + (26 if UNDO_LINE in self.answer_text else 0)
        height = min(int(self.window.winfo_screenheight() * 0.6), 100 + (y2 - y1) + 36 + extra)
        self._animate_to(self.WIDE, max(150, height))

    def _watch(self) -> None:
        """La réponse se construit sous la question, comme si elle s'écrivait."""
        try:
            if len(self.app.history) > self._watch_len:
                kind, _title, message = self.app.history[-1]
                self._watch_len = len(self.app.history)
                if not self.expanded:
                    self.expand()
                self.answer_kind = kind
                full = message if len(message) < 900 else message[:900] + "…"
                self.answer_text = full
                self._grow_for_answer()
                steps = typing_steps(full, max_seconds=0.8)
                self._typing = getattr(self, "_typing", 0) + 1
                ticket = self._typing

                def step(i: int = 0) -> None:
                    if ticket != self._typing or not self.expanded:
                        return          # une nouvelle réponse (ou l'îlot refermé) prend la place
                    self.answer_text = full[: steps[i]]
                    if not self._job:
                        self.draw()
                    if i + 1 < len(steps):
                        self.window.after(16, step, i + 1)
                    else:
                        self.answer_text = full
                        self.draw()

                self.window.after(self.ANIM_MS, step)
            self.window.after(150, self._watch)
        except tk.TclError:
            pass

    def _open_full(self) -> None:
        self.collapse()
        self.app.root.deiconify()
        self.app.bring_to_front()


class CenterBar:
    """Barre en haut du bureau, centrée, pour parler à ios-ia comme à une recherche."""

    WIDTH = 760

    def __init__(self, app: IosIAGui, standalone: bool = False) -> None:
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.configure(bg=COLORS["accent"], padx=2, pady=2)
        inner = tk.Frame(self.window, bg="#0B0806", padx=16, pady=14)
        inner.pack(fill="both", expand=True)
        top = tk.Frame(inner, bg="#0B0806")
        top.pack(fill="x")
        tk.Label(top, text="ia", bg=COLORS["accent"], fg="#160B02", font=(FONT, 13, "bold"),
                 padx=9, pady=2).pack(side="left")
        self.entry = tk.Entry(top, bg="#0B0806", fg=COLORS["accent_light"], relief="flat",
                              insertbackground=COLORS["accent"], font=(FONT, 16))
        self.entry.pack(side="left", fill="x", expand=True, padx=12, ipady=6)
        tk.Label(top, text="Échap pour fermer", bg="#0B0806", fg=COLORS["muted"],
                 font=(FONT, 8)).pack(side="right")
        self.answer = tk.Label(inner, text="Parle à ios-ia : « pourquoi mon ordi est lent ? », "
                                           "« range mes téléchargements »…",
                               bg="#0B0806", fg=COLORS["muted"], font=(FONT, 11), justify="left",
                               wraplength=self.WIDTH - 60, anchor="w")
        self.answer.pack(fill="x", pady=(12, 0))
        self.entry.bind("<Return>", self._send)
        self.window.bind("<Escape>", lambda e: self.close(standalone))
        self.window.update_idletasks()
        screen_w = self.window.winfo_screenwidth()
        self.bottom = app.prefs.get("barre_position", "haut") == "bas"
        self.window.geometry(f"{self.WIDTH}x150+{(screen_w - self.WIDTH) // 2}+{self._y(150)}")
        self.entry.focus_force()
        self.standalone = standalone
        self._watch_len = len(app.history)
        self._watch()

    def _send(self, _event=None) -> None:
        text = self.entry.get().strip()
        if not text or self.app.pending:
            return
        self.entry.delete(0, "end")
        self.answer.configure(text="L’IA prépare une réponse…", fg=COLORS["muted"])
        self._watch_len = len(self.app.history) + 1  # le message « Toi » sera ajouté
        self.app.ask(text)

    def _watch(self) -> None:
        """Affiche dans la barre la dernière réponse arrivée dans la conversation."""

        try:
            if len(self.app.history) > self._watch_len:
                kind, _title, message = self.app.history[-1]
                _fill, _border, color = bubble_colors(kind)
                short = message if len(message) < 420 else message[:420] + "…"
                self.answer.configure(text=short, fg=COLORS["text"] if kind != "error" else color)
                self._watch_len = len(self.app.history)
                self.window.update_idletasks()
                height = self.window.winfo_reqheight()
                x = (self.window.winfo_screenwidth() - self.WIDTH) // 2
                self.window.geometry(f"{self.WIDTH}x{height}+{x}+{self._y(height)}")
            self.window.after(120, self._watch)
        except tk.TclError:
            pass

    def _y(self, height: int) -> int:
        screen_h = self.window.winfo_screenheight()
        margin = max(24, int(screen_h * 0.04))
        return screen_h - height - margin - 40 if self.bottom else margin

    def close(self, standalone: bool) -> None:
        self.window.destroy()
        if standalone:
            self.app.close()


def main(argv: list[str] | None = None) -> int:
    if tk is None:
        print("Tkinter n'est pas disponible dans cette installation Python.", file=sys.stderr)
        return 1
    from .cli import build_parser, create_agent
    from .service_client import ServiceError

    parser = build_parser()
    parser.prog = "ios-ia-gui"
    parser.add_argument("--barre", action="store_true",
                        help="ouvrir seulement la barre en haut du bureau")
    parser.add_argument("--bureau", action="store_true",
                        help="ouvrir ios-ia en bureau plein écran (barre, conversation, dock)")
    parser.add_argument("--question", metavar="TEXTE",
                        help="poser une question à ios-ia (la barre du bureau LexOS s'en sert) : "
                             "la fenêtre déjà ouverte la reçoit, sinon une fenêtre s'ouvre")
    args = parser.parse_args(argv)
    if args.question is not None and instance.send_question(args.question):
        return 0
    if getattr(args, "ilot", False) and os.name == "nt":
        try:   # Windows : permettre à la pastille déjà ouverte de passer devant
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # type: ignore[attr-defined]
        except (OSError, AttributeError):
            pass
    if getattr(args, "ilot", False) and instance.send_question(instance.OPEN):
        return 0          # la pastille roule déjà : Ctrl+Alt+I l'ouvre, sans en faire une 2e
    if args.request:
        parser.error("ios-ia-gui ne prend pas de demande positionnelle.")
    try:
        root = tk.Tk(className="ios-ia")
    except tk.TclError as exc:
        print(f"Impossible d'ouvrir l'interface graphique : {exc}", file=sys.stderr)
        return 1
    try:
        icon = Path(__file__).with_name("icones") / "ios-ia-256.png"
        root.iconphoto(True, tk.PhotoImage(file=str(icon)))
    except (tk.TclError, OSError):
        pass  # Une icône manquante ne doit jamais empêcher l'ouverture.
    try:
        agent = create_agent(args)
        apply_user_theme(agent.service.state()["theme"])
    except ServiceError as exc:
        root.destroy()
        print(f"Impossible d'utiliser le service système : {exc}", file=sys.stderr)
        return 1
    if args.bureau:
        prefs = load_interface_prefs()
        prefs["mode"] = "bureau"
        save_interface_prefs(prefs)
    app = IosIAGui(root, agent, mode="fenetre" if (args.question is not None or args.ilot)
                   and not args.bureau else None)
    instance.listen(lambda question: app.ui_queue.put(("remote_question", question)))
    if args.question:
        root.after(600, lambda: app.ui_queue.put(("remote_question", args.question)))
    if args.ilot:
        root.withdraw()
        root.protocol("WM_DELETE_WINDOW", root.withdraw)   # fermer la fenêtre garde l'îlot
        app.island = IaIsland(app, standalone=True)
    elif args.barre:
        root.withdraw()
        CenterBar(app, standalone=True)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
