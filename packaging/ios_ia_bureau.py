"""Point d'entrée de ios-ia-bureau.exe (interface graphique) pour PyInstaller."""

import sys

from ios_ia.gui import main

if len(sys.argv) == 1:
    # Double-clic : le cerveau hybride est le choix le plus utile par défaut.
    sys.argv += ["--provider", "hybride"]
raise SystemExit(main())
