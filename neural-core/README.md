# Neural Core

Un hologramme 3D qui réagit en direct aux actions de Claude Code. Il montre des événements (fichier lu, commande lancée…), pas les pensées de Claude.

Il faut Python 3.9 ou plus, et Claude Code sur le même ordinateur. Rien d'autre à installer.

```sh
python neural_core.py install    # une seule fois, puis relance Claude Code
python neural_core.py start      # ouvre http://127.0.0.1:4747
```

Sur Mac et Linux, écris `python3`. Si tu déplaces ce dossier, relance `install`.

| Dans Claude Code | Dans l'hologramme |
|---|---|
| Tu envoies un message | Onde depuis le noyau |
| Lecture, recherche de fichiers | Crête de droite, bleue |
| Modification de fichiers | Crête de gauche, violette |
| Commande dans le terminal | Crête du bas, rose |
| Web, sous-agents, autres outils | Crête du haut, blanche |
| Sous-agent en cours | Le nuage bleu s'illumine et s'agite |
| Attend ton accord | Noyau blanc |
| Un outil échoue | Noyau rouge |

Glisse pour tourner, molette ou pincement pour zoomer.

`install` ajoute des hooks à `~/.claude/settings.json`, après en avoir fait une copie. `python neural_core.py uninstall` les retire.

Tout reste sur ta machine. La page reçoit le type d'action, le nom de l'outil, le nom du fichier sans son chemin et des identifiants techniques, jamais tes messages, tes commandes ni le contenu des fichiers.

Les sessions Claude Code dans le cloud (claude.ai/code) tournent sur une autre machine : elles n'animent pas ce cerveau.
