# Audit et correctifs — 3 décembre 2026

## État

Projet : [`fvegiard/dr-estimation-ia`](https://github.com/fvegiard/dr-estimation-ia).
Base examinée : `776cd32e5c31274aa301c352561891e002a3fa24`.
Branche de travail : `codex/audit-fixes-2026-12-03`.

Le dépôt a été cloné et corrigé dans l'environnement cloud de cette session, avec trois agents de travail et des relectures indépendantes. Copilot n'a pas été utilisé. L'inventaire initial compte 2 246 fichiers suivis, dont 254 fichiers Python, JavaScript ou TypeScript. L'examen a porté sur les calculs et l'acceptation, le catalogue EEWin, les transports MCP, l'export Plan Expert et les contrôles automatisés. Cet inventaire ne constitue pas une preuve que chaque ligne est exempte de défaut.

**Résultat final : 484 tests Python réussis, 41 ignorés, aucun échec; 13 tests Node réussis.** Les cinq projets du jeu de référence ne régressent pas. L'analyse Ruff des noms non définis, la compilation Python et `git diff --check` passent. L'unique avertissement Python concerne la détection des cœurs du conteneur, déjà présente au départ.

Une tâche distincte dans le service **Codex Cloud** n'a pas pu être démarrée : l'API a refusé l'authentification et l'accès navigateur a été refusé par sa politique de sécurité. Les corrections et les tests décrits ici ont donc été exécutés dans l'environnement cloud de la session, sans prétendre qu'une tâche Codex Cloud a tourné.

## Défauts corrigés

| Domaine | Défaut reproduit ou vérifié | Comportement après correction | Preuve |
|---|---|---|---|
| Conservation de la base EEWin | Une reconstruction supprimait la base existante avant d'avoir réussi. Un produit en double déclenchait `UNIQUE constraint failed: products.code` après la perte de l'ancienne base. | Construction dans un répertoire temporaire sur le même volume, transaction terminée et connexion fermée avant remplacement. Une erreur conserve exactement la base originale. | [Comparaison avant/après](preuves/catalog-atomic-regression.json); `test_reconstruction_echouee_conserve_base_existante` |
| Gel du relevé | Un nouveau `.qpl` ajouté après le gel pouvait être sélectionné et conduire à `PRÊT POUR DÉCISION FRANCIS`, sans appartenir au gel. | Le fichier sélectionné doit appartenir au gel d'origine. Une relance ne peut pas agrandir rétroactivement ce gel. | [Avant](preuves/acceptation-avant.json), [après](preuves/acceptation-apres.json); `tests/test_boucle_acceptation.py` |
| Justifications | Une preuve sur E999 pouvait couvrir un désaccord d'E101 si les libellés et coordonnées étaient identiques. | L'identité de la feuille fait partie de la correspondance; la preuve de la mauvaise feuille laisse le désaccord incomplet. Les anciens tableaux avec indication de raster restent lisibles. | Mêmes reproductions; `tests/test_justifier.py` |
| Liens de téléchargement MCP | La signature utilisait la clé de l'environnement plutôt que la clé effective de l'application HTTP; une clé vide pouvait servir à signer. | Signature et validation avec la clé de l'application, transmise par le contexte de la requête. Aucune signature avec clé vide. Deux applications restent isolées dans un même processus. | `tests/test_mcp_audit_security.py`, transport HTTP réel avec clés synthétiques |
| Lots JSON-RPC | Les réponses déjà encodées en `bytes` ne pouvaient pas être sérialisées dans un tableau. Les entrées invalides étaient ignorées. | MCP `2025-03-26` renvoie des objets JSON et une erreur par entrée invalide. Lot vide et notifications respectent le contrat. Les versions plus récentes refusent tout le lot avant exécution. | `tests/test_demarrage_mcp.py`; [relecture indépendante](preuves/review-legacy-final.json) |
| Export PDF natif | Un fichier encore croissant pouvait être annoncé comme produit à l'échéance. Une limite de 25 s permettait un succès après 30 s. | Taille positive et trois observations consécutives identiques exigées avant l'échéance monotone. Une disparition réinitialise la stabilité; une lecture terminée trop tard est refusée. | 11 tests sans accès VM dans `tests/test_planexpert_export_audit.py`; [relecture indépendante](preuves/review-pdf-final.json) |
| Avertissements de chiffrage | L'export Excel ne renvoyait au client que le nombre d'avertissements et certaines lignes exclues. | Ajout de `warning_details` avec tous les messages. Le compteur `warnings` et `unpriced_lines` restent compatibles. | `tests/test_catalogue_warning_details.py` : SQLite synthétique → vrai client MCP → vrai Excel relu |
| Points d'entrée EEWin | `ModuleNotFoundError: No module named 'dre_estimation'` hors du répertoire du dépôt; `httpx` absent des dépendances directes. | Les scripts repèrent la racine réelle du dépôt. `httpx` est déclaré explicitement. | Import des quatre scripts depuis un dossier temporaire avec Python `-I -B` |
| Validation sans soumission | `ZeroDivisionError: division by zero` lorsqu'aucune soumission n'était admissible. | Résultat vide et message de vérification incomplète, sans taux de réussite inventé. | `test_validation_aucune_soumission_ne_divise_pas_par_zero` |
| Échantillons de parité | Génération déclenchée à l'import, chemin de base relatif au dossier courant et `random()` SQLite indépendant de la graine Python. | Point d'entrée explicite, base du `Store`, échantillonnage Python reproductible à partir de codes triés, connexion fermée même en cas d'erreur. | Import isolé; relecture indépendante avec 300 cas identiques malgré deux graines globales différentes |
| Lanceur de campagne | Chemin Python Windows imposé sur toutes les plateformes. | Interpréteur explicitement configuré, puis environnement local utilisable, puis Python du `PATH`, selon la plateforme. Lancement sans shell conservé. | 13 tests Node; lancement réel du Python de secours sous Linux |
| Couverture de la CI | Tests Node et tests du catalogue omis; les tests d'unités dépendaient des CSV de production absents. | CI avec Node 26 et les deux suites Python. Petites tables d'unités synthétiques et configuration pytest commune pour les exécutions combinées ou isolées. | `pytest.ini`, fichiers sous `eewin/catalogue-llm/tests/fixtures/`, `.github/workflows/ci.yml` |

## Vérifications

La suite principale avant modification donnait **421 tests réussis**, avec un avertissement lié à la détection des cœurs physiques. L'ajout de tests de régression a exposé les défauts que cette suite initiale ne couvrait pas.

### Exécution reproductible

Depuis la racine du dépôt, dans un environnement possédant `uvx` et Node 26 :

```bash
uvx --python 3.14 --with-requirements requirements.txt --from pytest python -m pytest tests eewin/catalogue-llm/tests -q
node --test tests/*.mjs
uvx --python 3.14 --with-requirements requirements.txt --from pytest python -m src.validation.jeu_reference
uvx ruff check --select F821,F822,F823 --exclude .codex .
git diff --check
```

Le jeu de référence régénère ses rapports sous `dossiers/`. Pendant cet audit, ces sorties ont été conservées comme preuves, puis les seuls changements de date et de fins de ligne produits par la commande ont été retirés de la branche.

Environnement vérifié : **Python 3.14.10**, **MCP 2.3.0**, **pytest 9.2.0**, **PyMuPDF 2.2**, **httpx 0.29.0**, **Node 26.14.0**, **Ruff 0.17.6**. Les tests Node ont aussi réussi sous Node 24.22.3. Aucun GPU n'était exposé à cet environnement; les tests ont tourné sur CPU.

Les erreurs de configuration rencontrées pendant la correction ont aussi été réparées : le premier corpus synthétique manquait de `DescriptionEN`; le premier `conftest.py` ajouté au catalogue masquait celui de la suite principale (`ImportError: cannot import name 'FIXTURES' from 'conftest'`). Les fixtures contiennent maintenant les colonnes requises et le `pytest.ini` commun remplace ce second `conftest.py`.

### Chaîne complète et inspection visuelle

`tests/test_serveur_mcp.py::test_chaine_complete` passe par un vrai client MCP en mémoire : dépôt du PDF, préparation, extraction des occurrences, vérification et production des livrables. Le plan synthétique comporte six détecteurs et trois boîtes de jonction. Aucun modèle externe n'est appelé.

Les **trois pages du PDF** et la planche de contrôle ont été ouvertes et examinées : **9 repères sur les 9 symboles attendus**, deux familles, bordereau réparti sur deux pages, réserve présente. Ce résultat concerne le plan synthétique; il ne mesure pas la précision sur un chantier réel.

- [PDF produit](preuves/essai-releve.pdf)
- [Page 1](preuves/essai-page-1.png), [page 2](preuves/essai-page-2.png), [page 3](preuves/essai-page-3.png)
- [Planche de contrôle](preuves/essai-controle.png)

### Jeu de référence : aucune régression

Les cinq comparaisons ont des deltas de rappel et de précision de **0,0 point**. Les niveaux absolus restent ceux du dépôt :

| Projet | Marques humaines | Marques IA | Appariées | Manquantes IA | En trop IA | Rappel | Précision |
|---|---:|---:|---:|---:|---:|---:|---:|
| S-1714 | 7 502 | 7 385 | 7 219 | 283 | 166 | 96,2 % | 97,8 % |
| S-1715 | 401 | 359 | 313 | 88 | 46 | 78,1 % | 87,2 % |
| S-1769 | 116 | 141 | 113 | 3 | 28 | 97,4 % | 80,1 % |
| S-1811 | 681 | 811 | 676 | 5 | 135 | 99,3 % | 83,4 % |
| S-1844 | 708 | 773 | 564 | 144 | 209 | 79,7 % | 73,0 % |

[Sortie intégrale du jeu de référence](preuves/reference.log). Aucun `ACCEPTATION.md` n'est présent dans ces cinq dossiers. Un contrôle de non-régression réussi ne signifie donc pas que les relevés ont été acceptés ni que leurs écarts restants sont résolus.

## Limites et blocages

**Catalogue réel :** 41 tests qui nécessitent les données EEWin de production sont ignorés explicitement. Les tests synthétiques vérifient les conversions, la construction de la base, le chiffrage, les avertissements et l'export; ils ne valident pas les prix ni toutes les références de production.

**Plan Expert natif :** aucune VM Windows n'a été démarrée ou pilotée. Les 11 tests de fin d'export simulent l'horloge et les entrées/sorties. Le correctif refuse une observation tardive, mais une commande SSH déjà engagée peut dépasser l'échéance avant de rendre la main; son interruption reste gouvernée par le timeout SSH existant. La validation de l'export natif complet reste à faire dans sa VM autorisée.

**Codex Cloud :** `codex-cli 0.172.0-alpha.2` indiquait une session ChatGPT connectée, mais l'appel `codex cloud list` a renvoyé **`401 Unauthorized`** avec **`Could not parse your authentication token. Please try signing in again.`** Le lancement imbriqué du CLI a échoué avec **`failed to initialize in-process app-server client: Read-only file system (os error 30)`**. L'accès à `https://chatgpt.com/codex` a ensuite été refusé par la politique de sécurité du navigateur. Aucun de ces contrôles n'a été contourné et aucune clé n'a été remplacée.

**Avertissement d'environnement :** Joblib affiche `Could not find the number of physical cores` puis utilise les cœurs logiques. Cet avertissement existait avant les corrections et ne fait échouer aucun test; il n'a pas été masqué.

**Coût et quota :** aucun appel à une API de modèle payante ni création de VM n'a été lancé pour cet audit. Le coût de la session et le quota d'abonnement ne sont pas exposés par les outils utilisés; aucun montant n'est estimé.

## Sources officielles

Sources consultées le **3 décembre 2026**. Les révisions historiques sont utilisées pour la compatibilité avec les versions de protocole réellement négociées par le serveur; les pages dynamiques sans date d'édition affichée ne reçoivent pas de date inventée.

| Source | Version ou date connue | Usage |
|---|---|---|
| [MCP Python SDK — Context](https://py.sdk.modelcontextprotocol.io/api/mcp/server/mcpserver/context/) et [migration v2](https://py.sdk.modelcontextprotocol.io/migration/) | SDK v2, documentation dynamique | Injection du contexte HTTP et dépendance HTTP explicite |
| [Starlette — Requests](https://starlette.dev/requests/) | Documentation dynamique | État propre à chaque requête |
| [MCP 2025-03-26](https://modelcontextprotocol.io/specification/2025-03-26/basic) et [changelog 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/changelog) | 26 mars et 18 juin 2025 | Réception historique puis suppression des lots |
| [JSON-RPC 2.0, sections 6 et 7](https://www.jsonrpc.org/specification) | Mise à jour affichée : 4 janvier 2013 | Erreurs de lot, lot vide et notifications |
| [Python — remplacement de fichier](https://docs.python.org/3.14/library/os.html#os.replace) et [horloge monotone](https://docs.python.org/3.14/library/time.html#time.monotonic) | Documentation Python 3.14.10 | Préservation de la base et mesure du délai |
| [pytest — chemins d'import](https://docs.pytest.org/en/stable/explanation/pythonpath.html) | Documentation stable | Collecte combinée et exécution isolée |
| [actions/setup-node](https://github.com/actions/setup-node/blob/main/README.md) et [versions Node](https://nodejs.org/en/about/previous-releases) | Action v7; page Node mise à jour le 30 novembre 2026 | Node 26 dans la CI |
| [uv — outils](https://docs.astral.sh/uv/guides/tools/) et [Ruff — undefined-name](https://docs.astral.sh/ruff/rules/undefined-name/) | Documentation dynamique | Environnements isolés et recherche de noms non définis |
| [Codex — commandes développeur](https://learn.chatgpt.com/docs/developer-commands) | Documentation dynamique | Tentative documentée de lancement du service Cloud |

## Pièces de vérification

[Tests Python](preuves/tests-python.log) · [JUnit](preuves/tests-python.xml) · [Tests Node 26](preuves/tests-node.log) · [Analyse statique](preuves/ruff.log) · [Versions Python](preuves/runtime.json).
