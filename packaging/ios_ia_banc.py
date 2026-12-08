"""Point d'entrée de ios-ia-banc.exe (banc d'attaques) pour PyInstaller."""

from ios_ia.service_cli import run_embedded_service_if_requested

run_embedded_service_if_requested()

from ios_ia.banc_attaques import main

raise SystemExit(main())
