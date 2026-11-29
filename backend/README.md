# colabconnect (backend)

Serveur FastAPI + MCP de ColabConnect. Voir le [README principal](../README.md).

[English manual](../Documentation/Documentation.html#/en/overview) ·
[Manuel français](../Documentation/Documentation.html#/fr/overview) ·
[Dépannage](../Documentation/Documentation.html#/fr/troubleshooting).
Le lecteur est aussi disponible sur `/Documentation/Documentation.html` depuis
le serveur local, avant ou après la connexion Google.

- `colabconnect serve` : interface web et MCP (`/mcp`) sur http://127.0.0.1:8420
- `colabconnect mcp-stdio` : proxy MCP stdio vers un `serve` lancé
- `/cyeip` : pont CyEIP binaire authentifié ; voir `../docs/CYEIP.fr.md`
- `CyColabConnect-cli.exe mcp-stdio` : même proxy dans le paquet autonome
- `uv run pytest` : tests de bout en bout (faux Colab + vrai Jupyter local)
