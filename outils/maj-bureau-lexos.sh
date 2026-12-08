#!/usr/bin/env bash
# =============================================================================
#  maj-bureau-lexos.sh — mettre le bureau LexOS (démon / moteur) à jour dans le
#  Portail, même quand l'image est trop ancienne pour « lexos mise-a-jour ».
#
#  Ne touche QU'AU dossier /usr/lib/lexos/bureau. Il le prend dans le dépôt
#  lexOS-2.0 (seulement ce dossier : téléchargement léger), par le git de
#  Windows qui a déjà tes accès GitHub, comme ios-ia-maj. Une copie de sécurité
#  de l'ancien bureau est gardée.
#
#    bash ~/ios-ia/outils/maj-bureau-lexos.sh --essai     ce qui changerait, sans rien copier
#    bash ~/ios-ia/outils/maj-bureau-lexos.sh             la mise à jour (demande sudo)
#    bash ~/ios-ia/outils/maj-bureau-lexos.sh --annuler   remettre le bureau d'avant
# =============================================================================
set -euo pipefail

O=$'\033[38;5;208m'; V=$'\033[32m'; R=$'\033[0m'; RG=$'\033[31m'
ok()  { printf '  %s✓%s %s\n' "$V" "$R" "$*"; }
die() { printf '%serreur :%s %s\n' "$RG" "$R" "$*" >&2; exit 1; }

DEPOT="https://github.com/alexmarceauprevost812-source/lexOS-2.0.git"
CHEMIN="config/includes.chroot/usr/lib/lexos/bureau"
DEST="${LEXOS_BUREAU_DEST:-/usr/lib/lexos/bureau}"
SAUVEGARDE="${DEST}.avant-maj"

if [[ "${1:-}" == "--annuler" ]]; then
	[[ -d "$SAUVEGARDE" ]] || die "aucune copie de sécurité ($SAUVEGARDE)."
	sudo rm -rf "$DEST" && sudo cp -a "$SAUVEGARDE" "$DEST"
	ok "Bureau remis comme avant. Redémarre le Portail (wsl --shutdown, puis Ctrl+Alt+L)."
	exit 0
fi

# --- La source : le dossier bureau du dépôt, cloné côté Windows --------------
if [[ -n "${LEXOS_BUREAU_SRC:-}" ]]; then
	SRC="$LEXOS_BUREAU_SRC"                     # pour les bancs d'essai
else
	GIT=""
	for g in "/mnt/c/Program Files/Git/cmd/git.exe" "/mnt/c/Program Files/Git/bin/git.exe" \
	         "/mnt/c/Program Files (x86)/Git/cmd/git.exe"; do
		[[ -x "$g" ]] && { GIT="$g"; break; }
	done
	[[ -n "$GIT" ]] || die "le git de Windows est introuvable (Git for Windows)."
	WINUSER="$(cmd.exe /c 'echo %USERNAME%' 2>/dev/null | tr -d '\r' || true)"
	[[ -n "$WINUSER" && "$WINUSER" != "%USERNAME%" ]] || die "nom d'utilisateur Windows introuvable."
	CLONE="/mnt/c/Users/$WINUSER/lexos-bureau-source"
	CLONE_WIN="C:\\Users\\$WINUSER\\lexos-bureau-source"
	printf '%s»%s GitHub → Windows (seulement le dossier du bureau)\n' "$O" "$R"
	cloner() {
		#  core.autocrlf=false RANGÉ DANS LE DÉPÔT, avant le sparse-checkout : sinon
		#  le git de Windows (autocrlf=true) écrit les fichiers en CRLF et casse
		#  Python et JavaScript dans LexOS.
		"$GIT" -c core.autocrlf=false clone --depth 1 --filter=blob:none --sparse --no-checkout \
			"$DEPOT" "$CLONE_WIN" || die "téléchargement impossible (accès GitHub ?)."
		"$GIT" -C "$CLONE_WIN" config core.autocrlf false
		"$GIT" -C "$CLONE_WIN" config core.eol lf
		"$GIT" -C "$CLONE_WIN" sparse-checkout set "$CHEMIN"
		"$GIT" -C "$CLONE_WIN" checkout -q
	}
	if [[ ! -d "$CLONE/.git" ]]; then
		cloner
	else
		"$GIT" -C "$CLONE_WIN" config core.autocrlf false
		"$GIT" -C "$CLONE_WIN" -c core.autocrlf=false pull --ff-only || die "mise à jour du dépôt impossible."
	fi
	#  Une copie déjà écrite en CRLF (version précédente de cet outil) : on la
	#  refait proprement, une seule fois, sans rien demander.
	if grep -lq $'\r' "$CLONE/$CHEMIN/serveur.py" "$CLONE/$CHEMIN/web/demon.js" 2>/dev/null; then
		printf '%s»%s Fins de ligne Windows trouvées : nouveau téléchargement propre\n' "$O" "$R"
		rm -rf "$CLONE"
		cloner
	fi
	SRC="$CLONE/$CHEMIN"
fi
[[ -f "$SRC/serveur.py" && -f "$SRC/web/demon.js" ]] || die "dossier du bureau introuvable dans $SRC."

# Des fins de ligne Windows casseraient Python et JavaScript : on vérifie.
if grep -lq $'\r' "$SRC/serveur.py" "$SRC/web/demon.js" 2>/dev/null; then
	die "fichiers encore en fins de ligne Windows (CRLF) — envoie-moi ce message."
fi

if [[ "${1:-}" == "--essai" ]]; then
	printf '%s»%s Ce qui changerait dans %s :\n' "$O" "$R" "$DEST"
	diff -rq "$DEST" "$SRC" 2>/dev/null | sed "s#$SRC#(nouveau)#; s#$DEST#(actuel)#" | head -60 || true
	exit 0
fi

# --- La copie, avec une sauvegarde de l'ancien bureau ------------------------
printf '%s»%s Bureau LexOS → %s\n' "$O" "$R" "$DEST"
[[ -d "$SAUVEGARDE" ]] || sudo cp -a "$DEST" "$SAUVEGARDE"
sudo cp -a "$SRC/." "$DEST/"
sudo find "$DEST" -name '*.py' -exec chmod 644 {} +
ok "Bureau à jour (copie de l'ancien : $SAUVEGARDE)"
echo
echo "  Ferme le Portail (dans Windows : wsl --shutdown) puis rouvre-le avec Ctrl+Alt+L."
