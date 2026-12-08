"""Point d'entrée de ios-ia-bureau.exe (interface graphique) pour PyInstaller."""

from ios_ia.service_cli import run_embedded_service_if_requested

run_embedded_service_if_requested()

import sys

from ios_ia.gui import main

if len(sys.argv) == 1:
    # Double-clic : le cerveau hybride est le choix le plus utile par défaut.
    sys.argv += ["--provider", "hybride"]
raise SystemExit(main())
