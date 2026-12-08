"""Point d'entrée de ios-ia.exe (terminal IA) pour PyInstaller."""

from ios_ia.service_cli import run_embedded_service_if_requested

run_embedded_service_if_requested()

from ios_ia.cli import main

raise SystemExit(main())
