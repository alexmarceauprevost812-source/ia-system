"""Bureau graphique ios-ia : conversation, confirmations et journal."""

from __future__ import annotations

import queue
import sys
import threading

from .agent import Agent
from .gui_theme import (
    apply_user_theme,
    COLORS,
    TEMP_BACKGROUNDS,
    brain_from_agent,
    brain_style,
    journal_rows,
)
from .models import ActionRequest, ActionResult

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:  # Permet l'import des utilitaires sur un Python minimal.
    tk = None
    ttk = None


class ActionConfirmDialog:
    """Boîte de confirmation sombre, avec refus comme choix par défaut."""

    def __init__(self, parent, request: ActionRequest) -> None:
        self.result = False
        from .terminal import TerminalIA

        action_text = TerminalIA.describe(request)
        self.window = tk.Toplevel(parent)
        self.window.title("Autorisation requise — ios-ia")
        self.window.configure(bg=COLORS["surface"], padx=26, pady=24)
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self._refuse)
        self.window.bind("<Escape>", lambda event: self._refuse())

        tk.Label(
            self.window,
            text="L’IA demande une autorisation",
            bg=COLORS["surface"],
            fg=COLORS["accent"],
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w")
        tk.Label(
            self.window,
            text=f"L’IA veut {action_text}. Autoriser ?",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("Segoe UI", 11),
            wraplength=430,
            justify="left",
        ).pack(anchor="w", pady=(20, 8))
        tk.Label(
            self.window,
            text="Aucune action réelle ne sera effectuée sans ton accord.",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(0, 24))

        buttons = tk.Frame(self.window, bg=COLORS["surface"])
        buttons.pack(fill="x")
        tk.Button(
            buttons,
            text="Refuser",
            command=self._refuse,
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            activebackground=COLORS["border"],
            activeforeground=COLORS["text"],
            relief="flat",
            padx=22,
            pady=9,
        ).pack(side="left")
        tk.Button(
            buttons,
            text="Autoriser",
            command=self._allow,
            bg=COLORS["accent"],
            fg="#160B02",
            activebackground=COLORS["accent_light"],
            activeforeground="#160B02",
            relief="flat",
            padx=22,
            pady=9,
            font=("Segoe UI", 10, "bold"),
        ).pack(side="right")

        self.window.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.window.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.window.winfo_height()) // 2
        self.window.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.window.grab_set()
        self.window.focus_set()
        parent.wait_window(self.window)

    def _allow(self) -> None:
        self.result = True
        self.window.destroy()

    def _refuse(self) -> None:
        self.result = False
        self.window.destroy()


class IosIAGui:
    """Application principale, avec appels IA hors du fil graphique."""

    def __init__(self, root, agent: Agent) -> None:
        self.root = root
        self.agent = agent
        self.pending = False
        self.closed = False
        self.ui_queue = queue.Queue()
        self.background_index = 0
        self.root.title("ios-ia — Bureau IA")
        self.root.geometry("1180x760")
        self.root.minsize(940, 620)
        self.root.configure(bg=COLORS["background"])
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.set_brain(brain_from_agent(self.agent))
        self.refresh_journal()
        self.append_message(
            "system",
            "Bienvenue dans ios-ia. Pose une question ou demande une action. "
            "Les actions sensibles nécessitent toujours ton autorisation.",
        )
        self.root.after(100, self._process_ui_queue)

    def _build(self) -> None:
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        header = tk.Frame(self.root, bg=COLORS["background"], padx=24, pady=18)
        header.grid(row=0, column=0, sticky="ew")
        tk.Label(
            header,
            text="ios-ia",
            bg=COLORS["background"],
            fg=COLORS["accent"],
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")
        tk.Label(
            header,
            text="BUREAU IA",
            bg=COLORS["background"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(12, 24))
        self.brain_label = tk.Label(
            header,
            text="● IA",
            bg=COLORS["surface"],
            fg=COLORS["accent_light"],
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=7,
        )
        self.brain_label.pack(side="left")
        self._button(header, "Permissions", self.show_permissions).pack(side="right", padx=(8, 0))
        self.background_button = self._button(header, "Fond : Noir", self.cycle_background)
        self.background_button.pack(side="right", padx=(8, 0))
        self._button(header, "Nouvelle conversation", self.new_conversation).pack(side="right")

        self.body = tk.Frame(self.root, bg=COLORS["background"], padx=24)
        self.body.grid(row=1, column=0, sticky="nsew")
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(0, weight=1)

        conversation_card = tk.Frame(
            self.body,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=18,
            pady=16,
        )
        conversation_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        conversation_card.grid_columnconfigure(0, weight=1)
        conversation_card.grid_rowconfigure(1, weight=1)
        tk.Label(
            conversation_card,
            text="Conversation IA",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("Segoe UI", 13, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 12))

        text_frame = tk.Frame(conversation_card, bg=COLORS["surface"])
        text_frame.grid(row=1, column=0, sticky="nsew")
        text_frame.grid_columnconfigure(0, weight=1)
        text_frame.grid_rowconfigure(0, weight=1)
        self.conversation = tk.Text(
            text_frame,
            wrap="word",
            state="disabled",
            bg="#0B0A09",
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            selectbackground=COLORS["border"],
            relief="flat",
            padx=16,
            pady=14,
            font=("Segoe UI", 11),
            spacing1=3,
            spacing3=7,
        )
        self.conversation.grid(row=0, column=0, sticky="nsew")
        conversation_scroll = ttk.Scrollbar(
            text_frame, orient="vertical", command=self.conversation.yview
        )
        conversation_scroll.grid(row=0, column=1, sticky="ns")
        self.conversation.configure(yscrollcommand=conversation_scroll.set)
        self._configure_conversation_tags()

        input_frame = tk.Frame(conversation_card, bg=COLORS["surface_alt"], padx=10, pady=10)
        input_frame.grid(row=2, column=0, sticky="ew", pady=(14, 0))
        input_frame.grid_columnconfigure(0, weight=1)
        self.input = tk.Text(
            input_frame,
            height=3,
            wrap="word",
            bg=COLORS["surface_alt"],
            fg=COLORS["accent_light"],
            insertbackground=COLORS["accent"],
            relief="flat",
            font=("Segoe UI", 11),
            padx=8,
            pady=8,
        )
        self.input.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.input.bind("<Return>", self._on_return)
        self.send_button = tk.Button(
            input_frame,
            text="Envoyer",
            command=self.send_current,
            bg=COLORS["accent"],
            fg="#160B02",
            activebackground=COLORS["accent_light"],
            activeforeground="#160B02",
            disabledforeground=COLORS["muted"],
            relief="flat",
            padx=18,
            pady=10,
            font=("Segoe UI", 10, "bold"),
        )
        self.send_button.grid(row=0, column=1, sticky="s")

        journal_card = tk.Frame(
            self.body,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=16,
            pady=16,
            width=370,
        )
        journal_card.grid(row=0, column=1, sticky="nsew")
        journal_card.grid_propagate(False)
        journal_card.grid_columnconfigure(0, weight=1)
        journal_card.grid_rowconfigure(1, weight=1)
        tk.Label(
            journal_card,
            text="Journal des actions",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("Segoe UI", 13, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 12))

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "iosia.Treeview",
            background="#0B0A09",
            fieldbackground="#0B0A09",
            foreground=COLORS["text"],
            bordercolor=COLORS["border"],
            rowheight=32,
            font=("Segoe UI", 9),
        )
        style.configure(
            "iosia.Treeview.Heading",
            background=COLORS["surface_alt"],
            foreground=COLORS["accent_light"],
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map("iosia.Treeview", background=[("selected", COLORS["border"])])
        self.journal = ttk.Treeview(
            journal_card,
            columns=("time", "action", "status", "brain"),
            show="headings",
            style="iosia.Treeview",
        )
        for column, title, width in (
            ("time", "Heure", 52),
            ("action", "Action", 110),
            ("status", "Statut", 75),
            ("brain", "Cerveau", 68),
        ):
            self.journal.heading(column, text=title)
            self.journal.column(column, width=width, minwidth=45, stretch=True)
        self.journal.grid(row=1, column=0, sticky="nsew")
        self._button(journal_card, "Actualiser le journal", self.refresh_journal).grid(
            row=2, column=0, sticky="ew", pady=(12, 0)
        )

        footer = tk.Frame(self.root, bg=COLORS["background"], padx=24, pady=12)
        footer.grid(row=2, column=0, sticky="ew")
        self.status_label = tk.Label(
            footer,
            text="",
            bg=COLORS["background"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        )
        self.status_label.pack(side="left")
        tk.Label(
            footer,
            text="Fonds temporaires unis · images à venir",
            bg=COLORS["background"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(side="right")
        self._show_mode()

    def _configure_conversation_tags(self) -> None:
        self.conversation.tag_configure(
            "user", foreground=COLORS["accent_light"], font=("Segoe UI", 11, "bold")
        )
        self.conversation.tag_configure("claude", foreground=COLORS["accent"])
        self.conversation.tag_configure("ollama", foreground=COLORS["ollama"])
        self.conversation.tag_configure("regles", foreground=COLORS["muted"])
        self.conversation.tag_configure("system", foreground=COLORS["muted"])
        self.conversation.tag_configure("error", foreground=COLORS["danger"])
        self.conversation.tag_configure("hybride", foreground=COLORS["accent_light"])
        self.conversation.tag_configure("inconnu", foreground=COLORS["accent_light"])

    @staticmethod
    def _button(parent, text, command):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=COLORS["surface_alt"],
            fg=COLORS["accent_light"],
            activebackground=COLORS["border"],
            activeforeground=COLORS["text"],
            relief="flat",
            padx=12,
            pady=7,
            font=("Segoe UI", 9),
        )

    def _show_mode(self) -> None:
        mode = (
            "Mode réel · confirmation avant chaque action"
            if self.agent.service.state().get("execute")
            else "Mode simulation · aucune application ouverte réellement"
        )
        self.status_label.configure(text=mode)

    def set_brain(self, name: str | None) -> None:
        label, color = brain_style(name)
        self.brain_label.configure(text=f"● {label}", fg=color)

    def append_message(self, kind: str, message: str) -> None:
        labels = {
            "user": "Toi",
            "claude": "Claude",
            "ollama": "Ollama",
            "regles": "Règles hors ligne",
            "hybride": "IA hybride",
            "system": "ios-ia",
            "error": "Erreur",
            "inconnu": "IA",
        }
        self.conversation.configure(state="normal")
        self.conversation.insert("end", f"{labels.get(kind, 'IA')}\n", kind)
        self.conversation.insert("end", f"{message.strip()}\n\n", kind)
        self.conversation.configure(state="disabled")
        self.conversation.see("end")

    def _on_return(self, event):
        if event.state & 0x0001:  # Maj+Entrée : nouvelle ligne.
            return None
        self.send_current()
        return "break"

    def send_current(self) -> None:
        if self.pending:
            return
        text = self.input.get("1.0", "end-1c").strip()
        if not text:
            return
        self.input.delete("1.0", "end")
        self.append_message("user", text)
        self.pending = True
        self.send_button.configure(state="disabled", text="En cours…")
        self.status_label.configure(text="L’IA prépare une réponse…")
        threading.Thread(target=self._worker, args=(text,), daemon=True).start()

    def _worker(self, text: str) -> None:
        try:
            result = self.agent.handle(text, confirm=self._confirm_from_worker)
        except Exception as exc:  # L'interface reste utilisable après une erreur inattendue.
            result = ActionResult(False, f"Erreur inattendue : {exc}")
        self.ui_queue.put(("result", result))

    def _process_ui_queue(self) -> None:
        """Exécute tous les appels Tkinter dans le fil principal."""

        while True:
            try:
                item = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            kind = item[0]
            if kind == "result":
                self._finish(item[1])
            elif kind == "confirm":
                _, request, answer, finished = item
                try:
                    dialog = ActionConfirmDialog(self.root, request)
                    answer.append(dialog.result)
                finally:
                    finished.set()
        if not self.closed:
            self.root.after(100, self._process_ui_queue)

    def _confirm_from_worker(self, request: ActionRequest) -> bool:
        finished = threading.Event()
        answer = []
        self.ui_queue.put(("confirm", request, answer, finished))
        while not finished.wait(0.1):
            if self.closed:
                return False
        return bool(answer and answer[0])

    def _finish(self, result: ActionResult) -> None:
        if self.closed:
            return
        brain = "regles" if result.warning else brain_from_agent(self.agent)
        self.set_brain(brain)
        if result.warning:
            self.append_message("system", f"Passage en mode secours : {result.warning}")
        message = result.message
        if result.ok and "theme" in result.data:
            message += " Les couleurs de cette fenêtre changeront au prochain démarrage."
        self.append_message(brain if result.ok else "error", message)
        self.pending = False
        self.send_button.configure(state="normal", text="Envoyer")
        self._show_mode()
        self.refresh_journal()

    def refresh_journal(self) -> None:
        for item in self.journal.get_children():
            self.journal.delete(item)
        for row in journal_rows(self.agent.service.recent_actions(20)):
            action = row["action"] + (f" · {row['detail']}" if row["detail"] else "")
            self.journal.insert(
                "",
                "end",
                values=(row["time"], action, row["status"], row["brain"]),
            )

    def new_conversation(self) -> None:
        if self.pending:
            return
        self.agent.reset()
        self.conversation.configure(state="normal")
        self.conversation.delete("1.0", "end")
        self.conversation.configure(state="disabled")
        self.append_message("system", "Nouvelle conversation. Le contexte a été effacé.")
        self.set_brain(brain_from_agent(self.agent))

    def cycle_background(self) -> None:
        self.background_index = (self.background_index + 1) % len(TEMP_BACKGROUNDS)
        name, color = TEMP_BACKGROUNDS[self.background_index]
        self.root.configure(bg=color)
        self.body.configure(bg=color)
        self.background_button.configure(text=f"Fond : {name}")

    def show_permissions(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("Permissions — ios-ia")
        window.configure(bg=COLORS["surface"], padx=24, pady=22)
        window.resizable(False, False)
        tk.Label(
            window,
            text="Permissions par action",
            bg=COLORS["surface"],
            fg=COLORS["accent"],
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", pady=(0, 16))
        labels = {"allow": "Autorisée", "confirm": "Confirmation requise", "deny": "Refusée"}
        for action, permission in self.agent.service.permissions().items():
            row = tk.Frame(window, bg=COLORS["surface"])
            row.pack(fill="x", pady=4)
            tk.Label(
                row,
                text=action,
                bg=COLORS["surface"],
                fg=COLORS["text"],
                width=24,
                anchor="w",
            ).pack(side="left")
            tk.Label(
                row,
                text=labels.get(permission, permission),
                bg=COLORS["surface"],
                fg=COLORS["accent_light"],
                anchor="w",
            ).pack(side="left")
        self._button(window, "Fermer", window.destroy).pack(anchor="e", pady=(18, 0))

    def close(self) -> None:
        self.closed = True
        try:
            self.agent.close()
        finally:
            self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    if tk is None:
        print("Tkinter n'est pas disponible dans cette installation Python.", file=sys.stderr)
        return 1
    from .cli import build_parser, create_agent
    from .service_client import ServiceError

    parser = build_parser()
    parser.prog = "ios-ia-gui"
    args = parser.parse_args(argv)
    if args.request:
        parser.error("ios-ia-gui ne prend pas de demande positionnelle.")
    try:
        root = tk.Tk(className="ios-ia")
    except tk.TclError as exc:
        print(f"Impossible d'ouvrir l'interface graphique : {exc}", file=sys.stderr)
        return 1
    try:
        from pathlib import Path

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
    IosIAGui(root, agent)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
