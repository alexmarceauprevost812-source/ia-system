"""Planificateurs d'intentions : Ollama par défaut, règles en secours."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata
from collections.abc import Callable, Sequence
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .apparence import normalize_theme
from .models import ActionRequest


class PlanningError(RuntimeError):
    """Le fournisseur d'IA n'a pas produit de plan exploitable."""


SYSTEM_PROMPT = """Tu es le planificateur du système ios-ia.
Réponds uniquement avec un objet JSON valide, sans Markdown ni explication.
Format : {"action": "nom", "arguments": {...}}.

Actions disponibles :
- respond : répondre à une question ou converser.
  arguments : {"message": "réponse en français"}
- open_application : ouvrir une application autorisée ; « claude » ouvre l'application Claude (ou claude.ai), « claude-code » ouvre le terminal avec Claude Code.
  arguments : {"name": un nom parmi firefox, code, edge, notepad, explorer, gedit, kate,
              parametres, moniteur, musique, boutique, terminal}
  (le service refuse les applications absentes du système courant)
- list_files : lister un dossier situé dans le dossier de travail.
  arguments : {"path": "."}
- show_settings : afficher la configuration non sensible.
  arguments : {}
- set_theme : changer les couleurs d'ios-ia.
  arguments : {"theme": "orange", "bleu-ciel", "vert", "violet", "rouge" ou "blanc"}
- set_wallpaper : changer le fond d'écran.
  Fond intégré : {"name": "lexos", "lexos-nomade", "lexos-crt", "lexos-pro" ou "lexos-secu"}
  Image du dossier de travail : {"path": "nom-de-l-image.png"}
- system_status : diagnostiquer l'ordi (lent, mémoire, processeur, disque, carte graphique).
  arguments : {}
- organize_downloads : ranger le dossier Téléchargements par type de fichier.
  arguments : {}
- undo_organize : annuler le dernier rangement des téléchargements.
  arguments : {}
- find_files : chercher des fichiers PAR LE SENS dans les dossiers personnels ; arguments {"query": "la description de l'utilisateur, dans ses mots"} (ex. « la photo du camion de l'hiver passé », « mon CV », « les vidéos de la semaine dernière »). ios-ia comprend le genre, la période et les mots proches.
  arguments : {"query": "mots du nom, ex. facture hydro"}
- biggest_files : montrer les plus gros fichiers (ce qui prend de la place).
  arguments : {}
- lexos_luminosite : régler la luminosité de l'écran (LexOS).
  arguments : {"niveau": nombre entier de 10 à 100}
- lexos_capture : prendre une capture de tout l'écran (LexOS).
  arguments : {}
- open_folder : ouvrir un dossier personnel.
- open_espace : ouvrir un fichier de « Mon espace » ; arguments {"name": "nom exact du fichier"}.
  Les fichiers joints sont indiqués dans le message entre crochets ; tu ne vois pas leur contenu.
- run_routine : lancer une routine de l'utilisateur (plusieurs pouvoirs d'un coup) ; arguments {"name": "travail" | "jeu" | "detente" | "menage" | autre nom}. Pour « mode travail », « mode jeu »…
- agenda_list : voir l'agenda d'un jour ; arguments {"jour": "aujourd'hui" | "demain" | "JJ/MM"}.
- agenda_add : ajouter un événement à l'agenda ; arguments {"titre": "...", "jour": "aujourd'hui" | "demain" | "JJ/MM",
  "heure": "14:30" (facultatif), "rappel": 15 | 30 | 60 | 120 (minutes avant, facultatif)}.
- use_connexion : lancer une application que l'utilisateur a branchée ; arguments {"name": "nom de la connexion"}.
  arguments : {"name": "telechargements", "documents", "images", "bureau", "videos" ou "musique"}

Choisis une seule action. N'invente aucune autre action ou application.
Pour une demande ambiguë ou une conversation générale, utilise respond.
N'ajoute jamais de commande shell, de code ou de champ supplémentaire.
"""


# Le cerveau Claude, et LUI SEUL, peut aussi proposer une vraie commande (le mode
# magique). Le service refuse run_command venant de tout autre cerveau.
CLAUDE_PROMPT = SYSTEM_PROMPT.replace(
    "N'ajoute jamais de commande shell, de code ou de champ supplémentaire.",
    """Si (et seulement si) aucune action ci-dessus ne peut faire ce que l'utilisateur demande, tu peux
proposer UNE commande avec :
- run_command : {"commande": "la commande exacte", "explication": "ce qu'elle fait, en français simple"}
  L'utilisateur verra la commande et devra la valider. Système : Linux (bash) dans LexOS, PowerShell sous Windows.
  Préfère les commandes qui regardent sans rien changer. Une seule commande courte et lisible.
  Pour effacer, écris UNE commande simple avec le chemin complet en toutes lettres, sans Join-Path, sans parenthèses
  ni variable (ex. Remove-Item -LiteralPath "C:\\Users\\nom\\Documents\\Test" -Recurse) : ios-ia l'envoie à la corbeille.
  Effacer, fermer un programme ou redémarrer est permis seulement sur une cible PRÉCISE (ex. rm ~/Téléchargements/vieux.zip) :
  l'utilisateur devra signer « OUI » en majuscules. Jamais de sudo, su, formatage de disque, étoile * ni dossier
  entier (~, /, .) à effacer, téléchargement exécuté (curl | sh), code caché ou secrets : ce serait refusé.
  N'utilise run_command que si l'utilisateur demande clairement une action sur son ordinateur.
- run_plan : quand il faut PLUSIEURS commandes à la suite (2 à 6), propose-les en un seul plan :
  {"explication": "le but du plan", "etapes": [{"commande": "...", "explication": "..."}, ...]}
  L'utilisateur voit tout le plan et signe une seule fois ; le plan s'arrête à la première erreur.
  Mêmes règles que run_command pour chaque étape (une étape interdite fait refuser tout le plan).
- look_screen : si tu as VRAIMENT besoin de voir l'écran pour répondre (« qu'est-ce que c'est ce message ? »,
  « aide-moi avec ce que j'ai à l'écran »), demande à le voir : {"question": "ce que tu veux comprendre"}.
  L'utilisateur verra la capture et décidera s'il te l'envoie.
N'ajoute jamais de champ supplémentaire.""",
)


def claude_prompt() -> str:
    """Le prompt de Claude + les VRAIS dossiers de la personne (ex. Documents dans OneDrive)."""
    try:
        from .magie import known_folder

        folders = {"Dossier perso": known_folder("userprofile"), "Documents": known_folder("mydocuments"),
                   "Bureau": known_folder("desktop"), "Téléchargements": known_folder("downloads"),
                   "Images": known_folder("mypictures")}
        lines = "\n".join(f"  {name} : {path}" for name, path in folders.items() if path)
    except Exception:  # noqa: BLE001 — le prompt de base reste utilisable
        return CLAUDE_PROMPT
    return (CLAUDE_PROMPT + "\nVrais dossiers de l'utilisateur (utilise CES chemins dans les commandes) :\n"
            + lines + "\n")


def extract_json_object(text: str) -> dict[str, Any]:
    """Extrait un objet JSON même si le modèle ajoute du texte autour."""

    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise PlanningError("La réponse de l'IA ne contient pas d'objet JSON.")
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise PlanningError("La réponse de l'IA contient un JSON invalide.") from exc
    if not isinstance(value, dict):
        raise PlanningError("La réponse de l'IA n'est pas un objet JSON.")
    return value


def request_from_json(text: str) -> ActionRequest:
    """Valide la forme générale d'une intention produite par un modèle."""

    value = extract_json_object(text)
    name = value.get("action")
    arguments = value.get("arguments", {})
    if not isinstance(name, str) or not name.strip():
        raise PlanningError("L'action de l'IA est absente ou invalide.")
    if not isinstance(arguments, dict):
        raise PlanningError("Les arguments de l'IA doivent former un objet.")
    return ActionRequest(name=name.strip(), arguments=arguments)


class OllamaPlanner:
    """Transforme une demande en intention au moyen d'un modèle Ollama local."""

    def __init__(
        self,
        model: str = "llama3.2:3b",
        base_url: str = "http://127.0.0.1:11434",
        timeout: float | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        # Un gros modèle local (ex. 5 Go) peut prendre plus d'une minute à se
        # charger la première fois : délai généreux, ajustable par variable.
        if timeout is None:
            try:
                timeout = float(os.getenv("IOS_IA_OLLAMA_TIMEOUT", "120"))
            except ValueError:
                timeout = 120.0
        self.timeout = timeout
        self.max_history = 12
        self.history: list[dict[str, str]] = []

    def reset(self) -> None:
        """Efface le contexte de la session interactive."""

        self.history.clear()

    def plan(self, text: str) -> ActionRequest:
        user_message = {"role": "user", "content": text}
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                *self.history,
                user_message,
            ],
            "options": {"temperature": 0.1},
        }
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            content = data["message"]["content"]
        except HTTPError as exc:
            raise PlanningError(
                f"Ollama a refusé la requête (HTTP {exc.code}). "
                f"Vérifie que le modèle {self.model!r} est installé."
            ) from exc
        except (URLError, TimeoutError, ConnectionError) as exc:
            raise PlanningError(
                "Ollama est inaccessible. Lance 'ollama serve', installe le modèle "
                f"{self.model!r}, puis réessaie."
            ) from exc
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise PlanningError("Ollama a renvoyé une réponse inattendue.") from exc
        if not isinstance(content, str):
            raise PlanningError("Le contenu renvoyé par Ollama est invalide.")
        request = request_from_json(content)
        self.history.extend(
            [user_message, {"role": "assistant", "content": content}]
        )
        self.history = self.history[-self.max_history :]
        return request


class ClaudePlanner:
    """Utilise Claude (gros cerveau) au moyen de la commande officielle `claude -p`.

    Passer par le Claude Code CLI officiel permet d'utiliser l'abonnement
    Claude de la personne qui est connectée sur la machine : l'usage est alors
    compté dans le crédit mensuel Agent SDK / `claude -p` du forfait. Aucun
    identifiant n'est lu, copié ou stocké par ios-ia.

    Attention : si la variable ANTHROPIC_API_KEY est définie, le CLI utilise
    cette clé API (facturée à l'usage) au lieu de l'abonnement.
    """

    def __init__(
        self,
        model: str = "sonnet",
        executable: str = "claude",
        timeout: float = 25,
        runner: Callable[..., subprocess.CompletedProcess] | None = None,
    ) -> None:
        self.model = model
        self.executable = executable
        self.timeout = timeout
        self._runner = runner or subprocess.run
        self.max_history = 12
        self.history: list[dict[str, str]] = []

    def reset(self) -> None:
        """Efface le contexte de la session interactive."""

        self.history.clear()

    def _prompt(self, text: str) -> str:
        if not self.history:
            return text
        lines = ["Conversation précédente (pour le contexte) :"]
        for message in self.history:
            who = "Utilisateur" if message["role"] == "user" else "ios-ia (JSON)"
            lines.append(f"{who} : {message['content']}")
        lines.append("")
        lines.append(f"Nouvelle demande : {text}")
        return "\n".join(lines)

    def _find(self) -> str | None:
        """Trouve Claude Code même quand ios-ia est lancé par le bureau.

        Une session graphique (le bureau LexOS, le démarrage automatique) n'a
        souvent PAS ~/.local/bin ni le dossier de Node dans son PATH : `which`
        ne trouvait rien et ios-ia disait « Claude n'est pas installé »."""

        found = shutil.which(self.executable)
        if found or os.path.isabs(self.executable):
            return found or (self.executable if os.access(self.executable, os.X_OK) else None)
        home = Path.home()
        candidates = [home / ".local" / "bin" / self.executable,
                      home / ".claude" / "local" / self.executable,
                      home / ".npm-global" / "bin" / self.executable,
                      Path("/usr/local/bin") / self.executable]
        candidates += sorted((home / ".nvm" / "versions" / "node").glob(f"*/bin/{self.executable}"), reverse=True)
        for candidate in candidates:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
        return None

    def available(self) -> bool:
        return self._find() is not None

    def plan(self, text: str) -> ActionRequest:
        executable = self._find() or self.executable
        env = os.environ.copy()
        folder = os.path.dirname(executable)
        if folder and folder not in env.get("PATH", "").split(os.pathsep):
            # Claude Code est un programme Node : Node est souvent rangé à côté.
            env["PATH"] = folder + os.pathsep + env.get("PATH", "")
        command = [
            executable,
            "-p",
            "--output-format",
            "json",
            "--model",
            self.model,
            "--system-prompt",
            claude_prompt(),
            # Claude ne reçoit aucun outil : il propose seulement une intention.
            "--tools",
            "",
        ]
        try:
            completed = self._runner(
                command,
                input=self._prompt(text),
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env=env,
                check=False,
            )
        except FileNotFoundError as exc:
            raise PlanningError(
                "Claude Code n'est pas installé. Installe-le, puis connecte-toi "
                "avec 'claude' une première fois."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise PlanningError("Claude n'a pas répondu à temps.") from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()[:200]
            raise PlanningError(
                "Claude a refusé la requête (connexion, forfait ou crédit épuisé ?)"
                + (f" : {detail}" if detail else ".")
            )
        try:
            envelope = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise PlanningError("Claude a renvoyé une réponse inattendue.") from exc
        if not isinstance(envelope, dict):
            raise PlanningError("Claude a renvoyé une réponse inattendue.")
        if envelope.get("is_error"):
            raise PlanningError(
                f"Claude a signalé une erreur : {str(envelope.get('result', ''))[:200]}"
            )
        content = envelope.get("result")
        if not isinstance(content, str):
            raise PlanningError("Le contenu renvoyé par Claude est invalide.")
        request = request_from_json(content)
        self.history.extend(
            [{"role": "user", "content": text}, {"role": "assistant", "content": content}]
        )
        self.history = self.history[-self.max_history :]
        return request


def _claude_look(self, image: Path | str, question: str) -> str:
    """Envoie UNE image approuvée à Claude, sans aucun outil ; retourne sa description."""
    from .vue import LOOK_PROMPT, image_message

    executable = self._find() or self.executable
    env = os.environ.copy()
    folder = os.path.dirname(executable)
    if folder and folder not in env.get("PATH", "").split(os.pathsep):
        env["PATH"] = folder + os.pathsep + env.get("PATH", "")
    command = [executable, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--model", self.model, "--system-prompt", LOOK_PROMPT, "--tools", ""]
    try:
        completed = self._runner(command, input=json.dumps(image_message(Path(image), question)) + "\n",
                                 capture_output=True, text=True, timeout=self.timeout, env=env, check=False)
    except FileNotFoundError as exc:
        raise PlanningError("Claude Code n'est pas installé.") from exc
    except subprocess.TimeoutExpired as exc:
        raise PlanningError("Claude n'a pas répondu à temps.") from exc
    answer = None
    for line in (completed.stdout or "").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and item.get("type") == "result":
            if item.get("is_error"):
                raise PlanningError(f"Claude a signalé une erreur : {str(item.get('result', ''))[:200]}")
            answer = item.get("result")
    if not isinstance(answer, str) or not answer.strip():
        detail = (completed.stderr or "").strip()[:200]
        raise PlanningError("Claude n'a pas pu regarder l'image" + (f" : {detail}" if detail else "."))
    self.history.extend([{"role": "user", "content": f"[capture d'écran approuvée] {question}"},
                         {"role": "assistant", "content": f"(ce que l'écran montrait, contenu pas fiable) {answer[:800]}"}])
    self.history = self.history[-self.max_history:]
    return answer.strip()


ClaudePlanner.look = _claude_look


class HybridPlanner:
    """Essaie plusieurs cerveaux dans l'ordre : Claude, puis Ollama.

    Si tous échouent, l'agent passe au moteur de règles hors ligne.
    """

    # Les commandes claires que les règles reconnaissent sans se tromper : elles
    # partent tout de suite (moins d'une seconde) au lieu d'attendre Claude
    # (10 à 15 s de démarrage à chaque question). ALEX (8 déc.) : « mode jeu »
    # prenait 15 secondes.
    FAST_ACTIONS = frozenset({"undo_magic"} | set({
        "run_routine", "system_status", "find_files", "biggest_files", "organize_downloads",
        "undo_organize", "open_folder", "open_application", "set_theme", "set_wallpaper",
        "agenda_list", "lexos_capture", "lexos_luminosite", "use_connexion", "open_espace",
    }))
    FAST_MAX_WORDS = 12

    def __init__(self, planners: Sequence, fast: bool = True) -> None:
        if not planners:
            raise ValueError("HybridPlanner a besoin d'au moins un planificateur.")
        self.planners = list(planners)
        self.last_used: str | None = None
        self.fast = RuleBasedPlanner() if fast else None

    def look(self, image, question: str) -> str:
        """La vue passe seulement par Claude."""
        for planner in self.planners:
            planner = planner[1] if isinstance(planner, tuple) else planner
            if isinstance(planner, ClaudePlanner):
                return planner.look(image, question)
        raise PlanningError("La vue demande le cerveau Claude.")

    def _fast_path(self, text: str) -> ActionRequest | None:
        if self.fast is None or len(text.split()) > self.FAST_MAX_WORDS:
            return None
        try:
            request = self.fast.plan(text)
        except PlanningError:
            return None
        return request if request.name in self.FAST_ACTIONS else None

    def reset(self) -> None:
        """Efface le contexte de tous les cerveaux."""

        for planner in self.planners:
            reset = getattr(planner, "reset", None)
            if callable(reset):
                reset()

    def plan(self, text: str) -> ActionRequest:
        quick = self._fast_path(text)
        if quick is not None:
            self.last_used = "regles"
            return quick
        errors: list[str] = []
        for planner in self.planners:
            name = type(planner).__name__.removesuffix("Planner").lower()
            available = getattr(planner, "available", None)
            if callable(available) and not available():
                errors.append(f"{name} : non installé")
                continue
            try:
                request = planner.plan(text)
            except PlanningError as exc:
                errors.append(f"{name} : {exc}")
                continue
            self.last_used = name
            return request
        raise PlanningError("Aucun cerveau IA disponible. " + " | ".join(errors))


class RuleBasedPlanner:
    """Secours hors ligne volontairement limité à quelques commandes."""

    @staticmethod
    def _normalize(text: str) -> str:
        decomposed = unicodedata.normalize("NFKD", text.lower())
        return "".join(char for char in decomposed if not unicodedata.combining(char))

    def reset(self) -> None:
        """Conserve une interface commune avec le planificateur Ollama."""

    def plan(self, text: str) -> ActionRequest:
        normalized = self._normalize(text).strip()
        if re.fullmatch(r"(?:stp |svp )?annule(?:r|s)?(?: (?:ca|ça|tout ca|la derniere (?:commande|action)|"
                        r"ce que tu (?:viens de faire|as fait)))?(?: stp| svp)?[ .!]*", normalized):
            return ActionRequest("undo_magic", {})
        attached = re.search(r"\[Fichiers joints dans Mon espace : (.+?) \(", text)
        if attached and re.search(r"\b(?:ouvre|ouvrir|montre|affiche|joue|lis)\b", normalized):
            return ActionRequest("open_espace", {"name": attached.group(1).strip()})
        if re.search(r"\b(agenda|calendrier)\b", normalized) or re.search(
                r"qu.?est.ce que j.?ai (?:a faire )?(aujourd.?hui|demain)", normalized):
            jour = "demain" if "demain" in normalized else "aujourd'hui"
            date_match = re.search(r"\b(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b", normalized)
            return ActionRequest("agenda_list", {"jour": date_match.group(1) if date_match else jour})
        routine = re.search(r"\b(?:mode|routine)\s+([a-z0-9][a-z0-9 -]{1,30})$", normalized)
        if routine:
            return ActionRequest("run_routine", {"name": routine.group(1).strip()})
        connexion = re.search(r"\b(?:lance|ouvre|demarre)\b\s+(?:ma |la )?connexion\s+(.+)$", normalized)
        if connexion:
            return ActionRequest("use_connexion", {"name": connexion.group(1).strip()})
        folder_match = re.search(
            r"\b(?:ouvre|ouvrir)\b.*?\b(telechargements?|documents?|images|photos|bureau|videos?|musique)\b",
            normalized,
        )
        if folder_match:
            return ActionRequest("open_folder", {"name": folder_match.group(1)})
        light_match = re.search(r"luminosite\D*(\d{1,3})", normalized)
        if light_match:
            return ActionRequest("lexos_luminosite", {"niveau": int(light_match.group(1))})
        if re.search(r"capture d.?ecran|screenshot", normalized):
            return ActionRequest("lexos_capture")
        lexos_app = re.search(
            r"\b(?:ouvre|ouvrir|lance|lancer)\b.*?\b(parametres|reglages|moniteur|musique|boutique|terminal)\b",
            normalized,
        )
        if lexos_app:
            name = {"reglages": "parametres"}.get(lexos_app.group(1), lexos_app.group(1))
            return ActionRequest("open_application", {"name": name})
        if re.search(r"prend\w* (de |toute )?la place|plus gros fichiers|gros fichiers|manque de place|plus de place", normalized):
            return ActionRequest("biggest_files")
        find_match = re.search(r"\b(?:trouve|trouver|cherche|chercher|ou est|ou sont|retrouve)\b(.+)", normalized) \
            or re.search(r"\b(?:montre|affiche)(?:-moi| moi)?\s+((?:mes|les|la|le)\s+(?:photos?|videos?|documents?|"
                         r"images?|musiques?|chansons?|fichiers?).*)", normalized)
        if find_match and "telecharg" not in find_match.group(1):
            return ActionRequest("find_files", {"query": find_match.group(1).strip(" ?.!")})
        if re.search(r"\b(?:ouvre|ouvrir|lance|lancer)\b.*\bclaude\s*code\b", normalized):
            return ActionRequest("open_application", {"name": "claude-code"})
        open_match = re.search(
            r"(?:ouvre|ouvrir|lance|lancer)(?:\s+(?:l[' ]application|application))?\s+([\w.-]+)",
            normalized,
        )
        if open_match:
            return ActionRequest(
                "open_application", {"name": open_match.group(1)}
            )
        if re.search(r"\bannule\w*\b.*\brangement\b", normalized):
            return ActionRequest("undo_organize")
        if re.search(r"\b(range|ranger|classe|classer|organise|organiser|menage)\b", normalized) and "telecharg" in normalized:
            return ActionRequest("organize_downloads")
        if re.search(r"\b(lent|lente|ralenti|rame|lag|performance|etat (de |du )?(mon )?(ordi|pc|systeme))", normalized):
            return ActionRequest("system_status")
        wallpaper_match = re.search(
            r"fond d.?ecran\D*?([\w.\-/]+\.(?:png|jpe?g|webp|bmp))", normalized
        )
        if wallpaper_match:
            return ActionRequest("set_wallpaper", {"path": wallpaper_match.group(1)})
        builtin_match = re.search(r"fond d.?ecran.*?\b(lexos(?:[ -](?:nomade?|crt|pro|secu))?)\b", normalized) or re.search(r"\bfond\b.*?\b(lexos(?:[ -](?:nomade?|crt|pro|secu))?)\b", normalized)
        if builtin_match:
            return ActionRequest("set_wallpaper", {"name": builtin_match.group(1).replace(" ", "-")})
        if "theme" in normalized or "couleur" in normalized:
            for word in re.findall(r"[\w-]+", normalized):
                if normalize_theme(word):
                    return ActionRequest("set_theme", {"theme": normalize_theme(word)})
            if "bleu ciel" in normalized:
                return ActionRequest("set_theme", {"theme": "bleu-ciel"})
        if "fichier" in normalized and any(
            verb in normalized for verb in ("liste", "affiche", "montre")
        ):
            return ActionRequest("list_files", {"path": "."})
        if "parametre" in normalized or "configuration" in normalized:
            return ActionRequest("show_settings")
        return ActionRequest(
            "respond",
            {
                "message": (
                    "Le moteur hors ligne ne comprend que l'ouverture d'une application, "
                    "la liste des fichiers, l'affichage des paramètres, le thème et le "
                    "fond d'écran. Lance Ollama "
                    "pour une conversation complète."
                )
            },
        )
