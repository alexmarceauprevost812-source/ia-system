"""Service système autonome : permissions, exécution et journalisation."""

from __future__ import annotations

from .actions import ActionBroker
from .journal import MemoryJournal, build_event
from .models import ActionRequest, ActionResult
from .permissions import DEFAULT_PERMISSIONS, SIDE_EFFECT_ACTIONS, Permission, PermissionPolicy


class SystemService:
    """Point d'entrée unique des actions, indépendant de l'IA et des interfaces."""

    def __init__(
        self,
        broker: ActionBroker | None = None,
        policy: PermissionPolicy | None = None,
        journal=None,
    ) -> None:
        self.broker = broker or ActionBroker()
        self.policy = policy or PermissionPolicy()
        self.journal = journal if journal is not None else MemoryJournal()

    def recent_actions(self, limit: int = 10) -> list[dict]:
        return self.journal.recent(limit)

    def state(self) -> dict:
        """État non sensible, exposé de la même façon en direct et en JSONL."""

        return {
            "execute": self.broker.execute,
            "provider": self.broker.provider,
            "model": self.broker.model,
            "root": str(self.broker.root),
            "theme": self.broker.appearance.theme(),
            "system": self.broker.system,
            "permissions_path": str(self.policy.path) if self.policy.path else None,
        }

    def permissions(self) -> dict[str, str]:
        return self.policy.as_dict()

    def verify_journal(self) -> tuple[bool, str] | None:
        verify = getattr(self.journal, "verify", None)
        return verify() if callable(verify) else None

    def dispatch(
        self,
        request: ActionRequest,
        confirm=None,
        brain: str | None = None,
        untrusted: bool = False,
    ) -> ActionResult:
        reload = getattr(self.policy, "reload_if_changed", None)
        if callable(reload):
            reload()
        if request.name == "run_routine":
            return self._routine(request, confirm, brain)
        if request.name in {"run_command", "run_plan"}:
            return self._magic(request, confirm, brain, untrusted)
        if request.name == "undo_magic":
            return self._undo(request, confirm, brain)
        if request.name == "look_screen":
            return self._look(request, confirm, brain)
        permission = self.policy.for_action(request.name)
        if permission == Permission.DENY:
            message = f"Action refusée : {request.name!r} n'est pas autorisée."
            if request.name in DEFAULT_PERMISSIONS and request.name in self.policy.missing_defaults():
                message += (
                    " C'est une nouvelle action d'ios-ia absente de ton fichier "
                    "permissions.json. Pour l'ajouter avec sa permission par défaut : "
                    "ios-ia --maj-permissions"
                )
            result = ActionResult.refusal(message)
            return self._finish(request, result, "refusee", brain)

        if request.name in SIDE_EFFECT_ACTIONS and not self.broker.execute:
            result = self.broker.dispatch(request, execute=False)
            return self._finish(request, result, "simulation", brain)

        if permission == Permission.CONFIRM:
            # Valider d'abord à blanc : on ne demande jamais « Autoriser ? »
            # pour une action que le courtier refuserait de toute façon.
            preview = self.broker.dispatch(request, execute=False)
            if not preview.ok:
                return self._finish(request, preview, "refusee", brain)
            if preview.data.get("nothing_to_do"):
                return self._finish(request, preview, "autorisee", brain)
            details = preview.data.get("preview")
            shown = (
                ActionRequest(request.name, {**request.arguments, "_apercu": details})
                if isinstance(details, str)
                else request
            )
            if confirm is None:
                result = ActionResult(
                    False,
                    "Confirmation requise : utilise le terminal interactif pour autoriser "
                    "cette action réelle.",
                    {"confirmation_required": True},
                )
                return self._finish(request, result, "confirmation_requise", brain)
            if not confirm(shown):
                result = ActionResult(
                    True,
                    "Action annulée : rien n’a été modifié.",
                    {"cancelled": True},
                )
                return self._finish(request, result, "annulee", brain)
            result = self.broker.dispatch(request)
            return self._finish(request, result, "autorisee", brain)

        result = self.broker.dispatch(request)
        return self._finish(request, result, "autorisee", brain)

    def _magic(self, request: ActionRequest, confirm, brain: str | None, untrusted: bool = False) -> ActionResult:
        """Le mode magique : Claude propose une commande (ou un plan), la personne le VOIT et signe."""
        from . import magie

        plan = request.name == "run_plan"
        what = "ce plan" if plan else "cette commande"
        if brain != "claude":
            return self._finish(request, ActionResult.refusal(
                "Seul Claude peut proposer des commandes. L'IA locale garde les pouvoirs connus d'ios-ia."),
                "refusee", brain)
        if self.policy.for_action("run_command") == Permission.DENY:
            return self._finish(request, ActionResult.refusal(
                "Le mode magique est désactivé. Active-le dans les Réglages d'ios-ia "
                "(ou : ios-ia --mode-magique oui) pour que Claude puisse proposer des commandes."),
                "refusee", brain)
        why = request.arguments.get("explication", "")
        raw = request.arguments.get("etapes") if plan else [{"commande": request.arguments.get("commande"),
                                                              "explication": why}]
        if (not isinstance(why, str) or not isinstance(raw, list) or not raw or len(raw) > magie.MAX_STEPS
                or not all(isinstance(e, dict) and isinstance(e.get("commande"), str) and e["commande"].strip()
                           and isinstance(e.get("explication", ""), str) for e in raw)):
            return self._finish(request, ActionResult(False, f"{'Plan' if plan else 'Commande'} proposé invalide "
                                                      f"(1 à {magie.MAX_STEPS} étapes)."), "refusee", brain)
        steps = []
        for number, entry in enumerate(raw, 1):
            command = magie.expand_known_paths(entry["commande"]).strip()
            color, reason = magie.classify(command)
            label = f"étape {number} " if plan else ""
            if color == magie.FORBIDDEN:
                return self._finish(request, ActionResult.refusal(
                    f"{'Plan' if plan else 'Commande'} refusé{'' if plan else 'e'} ({label}{magie.LABELS[color]} : "
                    f"{reason}). Même avec ta signature, ios-ia ne fera jamais ça."
                    f"{' Aucune étape n’a été faite.' if plan else ''}\nCommande proposée : {command[:300]}"),
                    "refusee", brain)
            if untrusted and magie.touches_network(command):
                return self._finish(request, ActionResult.refusal(
                    f"{'Plan refusé' if plan else 'Commande refusée'} ({label}⛔ règle du trio mortel) : la "
                    "conversation contient du contenu pas fiable (texte collé, lien, fichier téléchargé), alors "
                    "ios-ia coupe tout ce qui envoie ou reçoit par Internet. Commence une nouvelle conversation "
                    f"si c'est vraiment toi qui le veux.\nCommande proposée : {command[:300]}"), "refusee", brain)
            trash = magie.trash_targets(command) if color == magie.RED else None
            steps.append((command, color, reason, trash, entry.get("explication", "").strip()))
        color = magie.worst([c for _cmd, c, _r, _t, _w in steps])
        import time as _time
        now = _time.monotonic()
        recent = [t for t in getattr(self, "_magic_times", []) if now - t < 60]
        if len(recent) + len(steps) > magie.MAX_PER_MINUTE:
            return self._finish(request, ActionResult.refusal(
                f"Pause de sécurité : plus de {magie.MAX_PER_MINUTE} commandes dans la même minute. "
                "Attends un peu avant de continuer."), "refusee", brain)
        red_targets = next((t for _cmd, c, _r, t, _w in steps if c == magie.RED and t), None)
        defi = magie.challenge(color, red_targets, untrusted)
        if plan:
            lines = [f"{magie.LABELS[color]} — plan de {len(steps)} étapes : {why.strip()[:200] or 'proposé par Claude'}"]
            lines.append("Une seule signature pour tout le plan ; il s'arrête à la première erreur.")
            if any(t for *_x, t, _w in steps):
                lines.append("🗑️ Ce qui est effacé va à la CORBEILLE (récupérable).")
            if any(c == magie.RED and not t for _cmd, c, _r, t, _w in steps):
                lines.append("Attention : une étape ne se défait pas toujours.")
            for number, (command, c, _r, trash, w) in enumerate(steps, 1):
                lines.append(f"{number}. {magie.LABELS[c].split()[0]} {w[:120]}".rstrip())
                lines.append(f"   $ {command}")
            details = "\n".join(lines)
        else:
            command, color, reason, trash, _w = steps[0]
            head = f"{magie.LABELS[color]} — {why.strip()[:200] or reason}"
            if trash:
                head += "\n🗑️ ios-ia l'envoie à la CORBEILLE (récupérable), il ne l'efface pas pour de bon."
            elif color == magie.RED:
                head += f"\nAttention : {reason}. Ça ne se défait pas toujours."
            touched = magie.touched_paths(command) if color == magie.ORANGE else []
            if touched:
                head += "\n📁 Touche à : " + " · ".join(touched)
            details = f"{head}\n$ {command}"
        # La cage et l'annulation, dites AVANT de signer.
        from . import annuler

        cages = [magie.cage_plan(cmd, c) if not t else None for cmd, c, _r, t, _w in steps]
        undo_paths = annuler.paths_from([cmd for cmd, c, _r, t, _w in steps if c in (magie.ORANGE, magie.RED)
                                         and not t])
        extra = []
        shown_cages = [cg for cg in cages if cg is not None]
        if shown_cages:
            extra.append(magie.cage_label(shown_cages[0]) if len(shown_cages) == 1 else
                         ("🔒 Chaque étape dans sa cage." if all(cg["ok"] for cg in shown_cages)
                          else "🔓 Certaines étapes sans cage : " + "; ".join(
                              sorted({cg["pourquoi"] for cg in shown_cages if not cg["ok"]}))))
        if undo_paths:
            extra.append("↩️ Annulable : copie de sécurité avant, bouton « Annuler » après.")
        elif color in (magie.ORANGE, magie.RED) and not any(t for *_x, t, _w in steps):
            extra.append("↩️ Pas annulable : aucun chemin précis à sauvegarder.")
        if extra:
            first, _, rest = details.partition("\n")
            details = first + "\n" + "\n".join(extra) + ("\n" + rest if rest else "")
        if not self.broker.execute:
            return self._finish(request, ActionResult(True, f"Simulation (rien n'est exécuté) :\n{details}",
                                                      {"simulated": True}), "simulation", brain)
        if untrusted:
            first, _, rest = details.partition("\n")
            details = (f"{first}\n⚠️ Contenu pas fiable dans la conversation (texte collé, lien ou fichier) : "
                       f"vérifie que c'est bien TOI qui veux ça.\n{rest}")
        # Toujours une confirmation, même si le fichier de permissions dit « allow ».
        shown = ActionRequest(request.name, {**request.arguments, "_apercu": details, "_couleur": color,
                                             "_defi": defi, "_pas_fiable": bool(untrusted)})
        if confirm is None:
            return self._finish(request, ActionResult(False, f"Confirmation requise pour {what}.",
                                                      {"confirmation_required": True}), "confirmation_requise", brain)
        if not confirm(shown):
            done = "Plan annulé" if plan else "Commande annulée"
            return self._finish(request, ActionResult(True, f"{done} : rien n'a été exécuté.",
                                                      {"cancelled": True}), "annulee", brain)
        lines, all_ok, external = [], True, False
        magie.clear_progress()
        undo_id = annuler.prepare(undo_paths, steps[0][0] if not plan else (why or "plan")) if undo_paths else None
        try:
            for number, ((command, c, _r, trash, _w), cage) in enumerate(zip(steps, cages), 1):
                prefix = f"{number}. " if plan else ""
                if magie.stop_requested():
                    all_ok = False
                    lines.append(f"■ Arrêté par toi avant l'étape {number} : les étapes {number} à {len(steps)} "
                                 "n'ont pas été faites.")
                    break
                magie.write_progress(number, len(steps), command, c)
                self._magic_times = [t for t in getattr(self, "_magic_times", []) if _time.monotonic() - t < 60]
                self._magic_times.append(_time.monotonic())
                ok, output = magie.to_trash(trash) if trash else magie.run(command, should_stop=magie.stop_requested, cage=cage)
                external = external or magie.reads_untrusted(command)
                mark = "✓" if ok else "✗"
                lines.append(f"{prefix}{mark} $ {command}\n{output}")
                if not ok:
                    all_ok = False
                    if plan and number < len(steps):
                        lines.append(f"Plan arrêté à l'étape {number} : les étapes {number + 1} à {len(steps)} "
                                     "n'ont pas été faites.")
                    break
        finally:
            magie.clear_progress()
        if undo_id:
            lines.append("↩️ Annuler cette action")
        result = ActionResult(all_ok, "\n".join(lines), {"couleur": color, "contenu_externe": external,
                                                         "annuler": undo_id})
        return self._finish(request, result, "autorisee", brain)

    def _look(self, request: ActionRequest, confirm, brain: str | None) -> ActionResult:
        """La vue : capture d'écran montrée à la personne ; elle décide si elle part à Claude."""
        from . import vue

        if brain != "claude":
            return self._finish(request, ActionResult.refusal(
                "Seul Claude peut demander à voir l'écran."), "refusee", brain)
        question = request.arguments.get("question", "")
        if not isinstance(question, str):
            return self._finish(request, ActionResult(False, "Demande de vue invalide."), "refusee", brain)
        if not self.broker.execute:
            return self._finish(request, ActionResult(True, "Simulation : Claude demanderait à voir ton écran.",
                                                      {"simulated": True}), "simulation", brain)
        if confirm is None:
            return self._finish(request, ActionResult(False, "Il faut ta permission pour montrer l'écran.",
                                                      {"confirmation_required": True}), "confirmation_requise", brain)
        try:
            image = vue.capture()
        except OSError as exc:
            return self._finish(request, ActionResult(False, f"Capture d'écran impossible : {exc}"), "erreur", brain)
        shown = ActionRequest("look_screen", {"question": question[:300], "_image": str(image), "_defi": "oui",
                                              "_couleur": "orange",
                                              "_apercu": f"👁️ Claude veut voir ton écran pour : {question.strip()[:200] or 't aider'}\n"
                                                         "Voici EXACTEMENT l'image qui partirait. Rien d'autre. "
                                                         "Elle est effacée tout de suite après."})
        if not confirm(shown):
            vue.forget(image)
            return self._finish(request, ActionResult(True, "D'accord : l'écran n'a pas été montré, la capture est effacée.",
                                                      {"cancelled": True}), "annulee", brain)
        return self._finish(request, ActionResult(True, "Capture approuvée.", {"capture": str(image),
                                                                              "question": question[:500]}),
                            "autorisee", brain)

    def _undo(self, request: ActionRequest, confirm, brain: str | None) -> ActionResult:
        """Annuler la dernière commande du mode magique : remettre les fichiers comme avant."""
        from . import annuler

        ident = request.arguments.get("id") or annuler.last()
        text = annuler.describe(ident) if isinstance(ident, str) else None
        if not text:
            return self._finish(request, ActionResult(False, "Rien à annuler pour l'instant."), "refusee", brain)
        if not self.broker.execute:
            return self._finish(request, ActionResult(True, f"Simulation : annulerait « {text} »",
                                                      {"simulated": True}), "simulation", brain)
        shown = ActionRequest("undo_magic", {"id": ident, "_apercu": text})
        if confirm is None:
            return self._finish(request, ActionResult(False, "Confirmation requise pour annuler.",
                                                      {"confirmation_required": True}), "confirmation_requise", brain)
        if not confirm(shown):
            return self._finish(request, ActionResult(True, "Annulation abandonnée : rien n'a changé.",
                                                      {"cancelled": True}), "annulee", brain)
        ok, message = annuler.undo(ident)
        return self._finish(request, ActionResult(ok, message), "autorisee", brain)

    def _routine(self, request: ActionRequest, confirm, brain: str | None) -> ActionResult:
        """Une routine : toute la liste montrée, UNE permission pour le groupe.

        Chaque étape repasse quand même par tes permissions : une action
        interdite (deny) est sautée, jamais forcée ; sans --execute, tout
        reste en simulation, comme d'habitude."""
        from . import routines
        from .permissions import DEFAULT_PERMISSIONS as known

        permission = self.policy.for_action("run_routine")
        if permission == Permission.DENY:
            return self._finish(request, ActionResult.refusal("Les routines sont interdites dans tes permissions."),
                                "refusee", brain)
        found = routines.find_routine(request.arguments.get("name", ""))
        if found is None:
            names = ", ".join(sorted(routines.load_routines())) or "aucune"
            return self._finish(request, ActionResult(False, f"Routine inconnue. Tes routines : {names}."),
                                "refusee", brain)
        key, routine = found
        steps = routines.steps_of(routine, set(known) - {"run_routine"})
        if isinstance(steps, str):
            return self._finish(request, ActionResult.refusal(steps), "refusee", brain)
        allowed = [s for s in steps if self.policy.for_action(s.name) != Permission.DENY]
        skipped = [s.name for s in steps if s not in allowed]
        summary = routines.describe(key, routine, allowed)
        needs_ok = permission == Permission.CONFIRM or any(
            self.policy.for_action(s.name) == Permission.CONFIRM for s in allowed)
        if needs_ok:
            shown = ActionRequest("run_routine", {"name": key, "_apercu": summary})
            if confirm is None:
                return self._finish(request, ActionResult(
                    False, "Confirmation requise pour cette routine.", {"confirmation_required": True}),
                    "confirmation_requise", brain)
            if not confirm(shown):
                return self._finish(request, ActionResult(True, "Routine annulée : rien n’a été modifié.",
                                                          {"cancelled": True}), "annulee", brain)
        lines, ok = [f"Routine « {key} »"], True
        for step in allowed:
            # La permission du groupe couvre les étapes « confirm ».
            try:
                result = self.dispatch(step, confirm=lambda _r: True, brain=brain)
            except Exception as exc:  # noqa: BLE001 - une étape qui plante n'arrête pas les autres
                result = ActionResult(False, f"{step.name} : {exc}")
            mark = "✓" if result.ok else "✗"
            parts = [l.rstrip() for l in result.message.strip().splitlines() if l.strip()] or [step.name]
            lines.append(f"{mark} {parts[0]}")
            # Un résultat sur plusieurs lignes (l'état de l'ordi, l'agenda…) : on garde
            # l'essentiel, pas seulement le titre « État de ton ordi : ».
            if parts[0].endswith(":"):
                for extra in parts[1:5]:
                    if extra.strip().endswith(":"):
                        break               # une nouvelle section : on s'arrête là
                    lines.append(f"     {extra.strip()}")
            ok = ok and result.ok
        for name in skipped:
            lines.append(f"– {name} sauté : interdit dans tes permissions")
        return self._finish(request, ActionResult(ok, "\n".join(lines), {"routine": key}), "autorisee", brain)

    def _finish(
        self,
        request: ActionRequest,
        result: ActionResult,
        decision: str,
        brain: str | None,
    ) -> ActionResult:
        if result.data.get("simulated"):
            status = "simulee"
        elif result.data.get("cancelled"):
            status = "annulee"
        elif result.data.get("confirmation_required"):
            status = "confirmation_requise"
        elif result.ok:
            status = "reussie"
        elif result.data.get("refused"):
            status = "refusee"
        else:
            status = "erreur"
        result.data["decision"] = decision
        result.data["status"] = status

        # Une réponse conversationnelle n'est pas une action système à journaliser.
        if request.name != "respond":
            self.journal.append(
                build_event(
                    request.name,
                    request.arguments,
                    decision,
                    status,
                    result.ok,
                    brain,
                )
            )
        return result
