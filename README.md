# Smile Life — Documentation de référence du projet

> **Objet** : documenter l'existant du projet Smile Life (jeu de société en ligne), son architecture technique, son exploitation et ses pistes d'amélioration.
> **Mode de lecture** : §2–§3 donnent la synthèse produit et les fonctionnalités ; §4 est l'inventaire technique vérifié ; §5 couvre l'exploitation ; §6 liste les limites constatées ; §7 propose des améliorations priorisées ; §8 fournit glossaire, flux et check-list de mise à jour.
> **Date de rédaction** : 2026-12-27 — état constaté du répertoire de travail après les corrections des points 5.7 et 6.x (inclut la fonctionnalité bots IA : `backend/userIo/learningBotIO.py` et `backend/userIo/learningModel.py`, la suite `tests/` et la CI).
> **Avertissement** : les sections §2 à §6 décrivent des **faits vérifiés dans le code** (relecture des fichiers, comptages, recherches et suite `tests/`, 77 tests pytest passant au 2026-12-27). La section §7 contient uniquement des **pistes d'amélioration** et des idées produit non présentes dans l'existant. Le point 6.8 (`last_saved` du modèle IA) est conservé comme limite connue à la demande.

---

## 2. Synthèse produit

**Smile Life** est un jeu de société multijoueur en navigateur où chaque joueur construit sa vie et accumule des **smiles** avec des cartes :

- **Études et métier** : cartes études (`study__1`, `study__2`), métiers (`JobCard` et sous-classes), salaires (`salary__1` à `salary__4`) avec niveaux d'études et statuts (`interimère`, `fonctionnaire`, `rien`). La pose de `Bandit`/`Gourou` (variantes `_f` incluses) évalue le joueur courant (métier déjà posé, études, `JOB_MAX_STUDY_4`/`JOB_MAX_STUDY_5`) et est refusée si un joueur de la partie porte `Power.NO_BANDIT`/`Power.NO_GOUROU` (Policier), avec les motifs « Il y a une personne qui bloque les bandits/gourous » et « Vous avez déja un métier » ; `Bandit` ajoute `HAS_BEEN_BANDIT` au poseur.
- **Vie personnelle** : flirts, mariages, adultère, enfants (cartes `Children` / `ChildCard`).
- **Animaux et acquisitions** : animaux, maisons, voyages, objets magiques, potions, concert, nounou, sabre.
- **Épreuves et maléfices** : cartes `Hardship` (accident, maladie, divorce, burnout, licenciement, etc.) et `Malefice` (Alcatras, Mano Negra, Cas Burnas, etc.). Les cibles immunisées (`Power.NO_MALEFICES_EFFECT`, p. ex. rôle Ange) sont refusées en amont par `MaleficeCard.can_be_targeted`, avec le motif « Aucune cible valide : les adversaires sont immunisés aux maléfices. » ; Alcatras accorde `CAN_BE_JAILED` (chaînage vers `Prison`), conservé à sa défausse pour un Bandit ; `Prison` retire jusqu'à 2 cartes aléatoires puis repioche 2 et fait passer 3 tours (mains vides ou d'une carte gérées sans erreur).
- **Rôles et pouvoirs** : 10 rôles (Ange, Vampire, Sorcière, Sirène, Mutant, Magicien, Loup-Garou, Fée, Démon, Chasseur) avec pouvoir permanent et pouvoir éphémère.
- **Éphémérides** : cartes posées au centre modifiant les règles du tour (Éclipse, Équinoxe, Lune Bleue, Lune Rouge, Pleine Lune).
- **Cartes spéciales** : casino, arc-en-ciel, chance, étoile filante, anniversaire, tsunami, vengeance, piston, héritage, troc, clichés, égalité salariale, soirée entre filles, Girl Power, erreur d'étiquetage, redistribution des tâches.

**Parcours principaux** :

1. **Accueil / salles** : `/hub/` permet de créer une salle (pseudo + nombre de joueurs), d'en rejoindre une via son code à 5 caractères, ou d'observer une partie en cours.
2. **Lobby** : `/hub/lobby/<game_id>` attend les joueurs, permet à l'hôte de choisir un preset ou de composer un deck personnalisé, d'ajouter/retirer des bots (Aléatoire, IA Facile/Moyenne/Experte) et de lancer la partie.
3. **Partie** : `/game/<game_id>` affiche le plateau personnel (main, cartes posées par catégorie, pioche, défausse, rivière, scores, historique, actions) ; les actions passent par des routes HTTP et l'état est poussé en temps réel via Socket.IO (`game_update`).
4. **Observation** : `/hub/observe/<game_id>` puis `/game/<game_id>/observe/<player_name>` ouvre le plateau en lecture seule, avec sélecteur de joueur observé et blocage serveur (HTTP 403) des actions.

**Temps réel** : Flask-SocketIO en mode `gevent`. Le serveur diffuse l'état (`Game.to_dict(viewer=...)`) à chaque joueur dans une room dédiée (`player_{pseudo}_{game_id}`). Les overlays nécessitant une réponse du joueur combinent Socket.IO (état) et polling HTTP de `/game/<game_id>/pending` toutes les 500 ms côté client.

**Découplage interface/moteur** : le moteur (`backend/core/`) ne dépend pas de Flask. Toute interaction humaine ou bot passe par le contrat abstrait `UserIO` (`backend/userIo/interface.py`) : `WebIO` pour un joueur navigateur (file gevent + overlays), `BotIO` pour un bot aléatoire, `LearningBotIO` pour les bots IA.

**Thèmes** : mode clair/sombre sur le plateau, les overlays et les pages d'accueil/lobby/index via le composant `<theme-switcher>` (localStorage `app-theme`, remplacement des feuilles `css/light-mode/` par `css/dark-mode/`). Toutes les pages et les 9 overlays disposent de leurs variantes claire et sombre.

---

## 3. Fonctionnalités présentes par domaine

| Domaine | Fonctionnalités vérifiées dans le code |
|---|---|
| **Hub / salles / lobby** | Création de salle avec code unique à 5 caractères (majuscules + chiffres), hôte, liste de joueurs, `max_players`, statut `waiting`/`playing` ; seules les salles `waiting` avec de la place sont listées sur l'accueil (`rooms_open()`) ; rejoindre/quitter ; transfert d'hôte ou suppression si vide ; un joueur déjà inscrit peut reprendre une partie `playing` (`join_room` idempotent sans doublon, redirection `/game/<id>`) ; polling de `/hub/lobby/<game_id>/status` toutes les 2 s ; ajout/retrait de bots par l'hôte ; choix du type de bot à l'ajout via `<select>` (`Aléatoire`, `IA Facile`, `IA Moyenne`, `IA Experte`) ; lancement par l'hôte (`/game/start`). |
| **Presets et deck personnalisé** | 4 presets JSON dans `preset/` affichés dans le lobby (nom, description, nombre total de cartes). Éditeur de deck personnalisé pour l'hôte : onglets par extension (`TYPE1_ORDER`), sections par catégorie, recherche texte, compteurs +/- par carte, **vignettes d'images du catalogue** (`get_catalog_image_map()`), total en direct, enregistrement via `POST /hub/lobby/<game_id>/custom-deck`, rechargement de page. Le deck personnalisé prime sur le preset ; choisir un preset efface le deck personnalisé. |
| **Partie et actions** | Piocher depuis la pioche (`/draw`), la défausse (`/draw-discard`), la rivière (`/draw-river`) ; poser une carte (`/place`) ; défausser une carte de la main (`/discard`) ; défausse spéciale d'un métier (`/discard-job`), d'un mariage (`/discard-wedding`), d'un adultère (`/discard-adultery`) ; miser au casino (`/bet-on-casino`) ; arrêter un arc-en-ciel (`/stop-arc-en-ciel`) ; passer un tour (`/skip`) ; terminer une séquence de poses/défausses multiples (`/finish-turn`) ; utiliser le pouvoir éphémère du rôle (`/use-role-power`). |
| **Moteur de tour** | Phases `TurnState` : `PIOCHE`, `POSE`, `IN_DISCARDING`, `IN_PLACING` ; décorateurs `validate_player` et `validate_phase` ; tour inversé par `Power.AVEUGLEMENT` (pose avant pioche) ; compteurs d'effets `GameStateKey` (`CHANCE`, `ARC_EN_CIEL`, `NB_CARDS_DISCARD`, `NB_CARDS_PLACED`) ; mode `CLASSIC`/`RIVER` (3 cartes en rivière, déclenché par l'éphéméride `LuneBleu`). |
| **Overlays de questions (UserIO)** | `choice` (choix textuel), `card-picker` (sélection de cartes), `player-picker` (sélection de joueur), `salary-selector` (sélection de salaires pour payer une acquisition), `card-browser` (consultation de cartes), `show-hand` (consultation des mains), `hand-reorder` (réorganisation des mains par glisser-déposer), `error-labelling` (étiquetage : échanger des enfants entre joueurs), `troc-choice` (troquer/garder sur Éclipse), `card-detail` (fiche carte + actions contextuelles). Le serveur bloque la greenlet sur `gevent.queue.Queue` jusqu'à validation via `/submit`, `/submit-indices`, `/submit-hands` ou `/dismiss`. |
| **Éphémérides et pouvoirs** | 5 cartes éphémérides au catalogue ; `Game.get_ephemeride`/`set_ephemeride` ; effets de tour gérés dans `Game` et les cartes ; 51 valeurs dans l'enum `Power` (dont `HAS_DONE_ATTENTAT`) ; pouvoir de rôle permanent (`PlayerRole.powers`) et éphémère (`can_use_instant_power`, `apply_instant_power`) ; bouton « Pouvoir éphémère » dans la fiche carte du rôle (`card-actions.js`). |
| **Vue observateur** | Template `board-observer.html` (étend `board.html`) avec barre « 👁️ Observer » et pastilles pour changer de joueur observé (`/game/<game_id>/observe/<player_name>`) ; `window.IS_OBSERVER = true`, `window.IS_MY_TURN = false` ; accès à `board_as` réservé aux participants ou sessions observatrices (`POST /hub/observe/<game_id>`) ; côté serveur, session `observing_game_id` et garde `_observer_readonly` renvoyant `403` JSON « Mode observateur : lecture seule. » sur les routes d'action POST ; `/state` ne révèle aucune main à l'observateur et `/pending` renvoie `{"pending": null}`. |
| **Animations de cartes jouées** | `card-play-animation.js` expose `window.CardPlayAnimation.beforeUpdate/afterUpdate`, capture les rectangles des cartes avant reconstruction du plateau puis anime le déplacement vers la carte posée (durée de vol 650 ms, max 3 animations, respect de `prefers-reduced-motion`) ; calque `#card-animation-layer` dans `board.html` ; styles `card-animation.css`. |
| **Thèmes clair/sombre** | `<theme-switcher>` (`components/theme-switcher.js`) : options `☀️ Clair` / `🌙 Sombre`, clé localStorage `app-theme`, réécriture des liens `css/light-mode/` → `css/dark-mode/` dans tous les `<link rel="stylesheet">`, événement `themeChanged`. Présent sur `index.html`, `lobby.html`, `board.html`, `board-observer.html` et les overlays du plateau ; les 9 overlays ont leurs feuilles `light-mode` et `dark-mode`. |
| **Consultation / sélection de cartes** | Composant Web `<game-card>` (rendu image, nom, type, smiles, valeur, badge protégé ; tailles `sm`, `md`, `lg`, `salary`, `role` ; événement `card-click`) ; clic sur une carte → `window.openCard` → handler `card-detail` avec actions contextuelles (`CARD_ACTIONS` : jouer, défausser, démissionner, divorcer, supprimer adultère, miser, piocher rivière/défausse, pouvoir de rôle) ; `protected-cards.js` marque les cartes `is_protected`. |
| **Historique** | `Game.historique` alimenté par `add_to_history`, taille limitée à `HISTORY_SIZE = 5` ; `board.js` affiche jusqu'à 10 entrées (les 10 dernières, plus récente en haut) avec icônes `ACTION_ICONS` ; rendu initial dans `board.html`. |
| **Seed / presets** | Presets JSON rechargés à la demande (`load_presets`, `load_preset`) ; `bots.py` accepte `--seed` (appelle `random.seed`) et joue le preset `preset/standard.json`. |

---

## 4. Inventaire technique vérifié

### 4.1 Racine du projet

| Élément | État vérifié |
|---|---|
| `app.py` (93 lignes) | `create_app(secret_key=None)` : charge `.env` (`load_dotenv()`), lit la configuration via `config.get_config()` (`DEBUG`, `BASE_URL`, `HOST`, `PORT`, `LOG_LEVEL`, `CORS_ORIGINS`), configure `logging` (`LOG_LEVEL`), exige un `SECRET_KEY` hors DEBUG (argument, config ou env ; repli `dev-secret-key` uniquement en DEBUG, sinon `RuntimeError`), installe `ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_prefix=1)`, démarre `cleanup.start_cleanup_worker()`, initialise `SocketIO(async_mode='gevent', cors_allowed_origins=config.CORS_ORIGINS)` (avertit si `*` en production), enregistre `init_socketio`, `register_socket_events`, les blueprints `game_bp` et `hub_bp` ; routes `GET /` (redirection vers `hub.index`) et `GET /healthz` (JSON `{"status": "ok"}`, 200) ; context processor injectant `BASE_URL` aux templates. En `__main__` : `socketio.run(app, debug=app.config['DEBUG'], host=app.config['HOST'], port=app.config['PORT'], allow_unsafe_werkzeug=debug)`. |
| `config.py` (79 lignes) | **Utilisé par `app.py`** (`get_config(debug=None)` lit `DEBUG` depuis l'environnement, défaut `false`). `Config` lit `SECRET_KEY`, `BASE_URL`, `HOST` (`0.0.0.0`), `PORT` (`5000`), `LOG_LEVEL` (`INFO`) et `CORS_ORIGINS` (liste séparée par virgules ou `*`) ; `DevelopmentConfig` (`DEBUG=True`, CORS `*` si `CORS_ORIGINS` vide) et `ProductionConfig` (`DEBUG=False`, CORS `None` = même origine) ; dict `config` et `get_config`. |
| `requirements.txt` (9 lignes) | 9 dépendances **épinglées** : `Flask==3.1.2`, `Flask-SocketIO==5.5.1`, `python-socketio[client]==5.14.3`, `python-dotenv==1.2.2`, `eventlet==0.40.3`, `gevent==26.5.0`, `matplotlib==3.10.7`, `Werkzeug==3.1.3`, `pytest==9.2.0`. |
| `.env.example` (32 lignes) | Documentation de `BASE_URL`, `SECRET_KEY`, `DEBUG`, `HOST`/`PORT`, `CORS_ORIGINS`, `LOG_LEVEL` ; fichier `.env` absent à la racine. |
| `.gitignore` (6 motifs) | `__pycache__`, `venv`, `.venv`, `erreures.txt`, `ignore`, `.env`. |
| `README.md` (5 lignes) | Uniquement deux notes sur un problème « Attentat » (les enfants seraient supprimés, l'attentat resterait dans les cartes posées du poseur, désormais couvert par les tests) et un lien vers les règles PDF (undecent.fr, règles SL Girl Power 2023). |
| `tests/` (13 fichiers, 77 tests) | Suite pytest : `conftest.py` (fixtures app/`test_client`, store isolé et modèle IA redirigé vers un dossier temporaire, aucun écrit dans `saves/`), `helpers.py` et 11 modules (`test_engine_game_end.py`, `test_cards_t3.py`, `test_alcatras_malefices.py`, `test_bandit_gourou.py`, `test_catalog_t4.py`, `test_deck_validation.py`, `test_legacy_t7.py`, `test_lobby_bots.py`, `test_routes_t2_t5.py`, `test_templates_t6.py`, `test_config_health.py`). |
| `.github/workflows/ci.yml` | CI GitHub Actions sur `push`/`pull_request` : Python 3.10, `pip install -r requirements.txt`, `python -m compileall -q app.py config.py bots.py backend routes`, `python -m pytest -q`, Node.js 18 et `node --check` sur `static/js/board.js`, `board-stream.js`, `card-play-animation.js`, `components/theme-switcher.js`. |
| `Dockerfile` (23 lignes) / `.dockerignore` | Image `python:3.10-slim`, dépendances depuis `requirements.txt`, variables d'environnement par défaut (`DEBUG=false`, `CORS_ORIGINS=""`, `LOG_LEVEL=INFO`, `PORT=5000`), `EXPOSE 5000`, lancement `python app.py` mono-processus (gevent) ; `SECRET_KEY` à fournir à l'exécution. |
| `bots.py` (365 lignes) | Outil CLI de simulation bot vs bot et d'entraînement (voir §4.8) ; sans contournement runtime pour Vengeance. |
| `data/cards.json` | **Supprimé** (legacy non référencé ; le dossier `data/` n'est plus utilisé par le code). |
| `test.py` | **Supprimé** : ses notes (Étoile Filante, Médium, Divorce, Burn-out, Chance) sont couvertes par `tests/test_cards_t3.py` et `tests/test_engine_game_end.py`. |
| Dossiers | `backend/` (158 fichiers `.py`), `routes/` (2), `templates/` (13), `static/`, `preset/` (4), `saves/` (vide), `.venv/` (Python 3.10.12 ; Flask 3.1.2, Flask-SocketIO 5.5.1, python-socketio 5.14.3, python-dotenv 1.2.2, eventlet 0.40.3, gevent 26.5.0, gevent-websocket 0.10.1, matplotlib 3.10.7, Werkzeug 3.1.3, **pytest 9.2.0 installé**). Pas de `pyproject.toml`/`pytest.ini`. |

### 4.2 Backend applicatif et stockage

| Fichier | Symboles et comportement vérifié |
|---|---|
| `backend/hub.py` (225 lignes) | `MAX_CUSTOM_DECK_CARDS = 2000` ; `_generate_code(length=5)` ; `create_room(host, max_players)` crée `{id, host, players, max_players, status:'waiting', preset_id:None, custom_deck:None}` ; `get_room`, `get_open_rooms`, `join_room` (refuse partie introuvable, salle complète ou pseudo déjà présent en attente ; pour une partie `playing` encore vivante dans le processus, renvoie la salle **sans doublon ni `room_save`** si le pseudo est déjà inscrit, sinon refuse « Cette partie a déjà commencé. »), `leave_room` (retire le joueur, supprime si vide, transfère l'hôte sinon), `set_preset` (hôte uniquement, statut `waiting`, efface `custom_deck`), `_validate_custom_deck` (dict non vide, ids connus via `is_known_card_id`, quantités entières strictes — booléens et flottants non entiers refusés, valeurs ≤ 0 ignorées, total ≤ 2000), `set_custom_deck` (hôte uniquement, statut `waiting`, stocke le deck nettoyé et efface `preset_id`), `mark_playing`. |
| `backend/game.py` (197 lignes) | `BOT_INTERFACES` (4 entrées), `DEFAULT_BOT_TYPE='random'`, `BOT_TYPE_LABELS` (4 entrées), `get_bot_types()` ; `PRESET_DIR` = `preset/` (repli `presets/`) ; `load_presets()` (métadonnées `id`, `label`, `description`, `card_count`), `load_preset(preset_id)` ; `_build_cards(preset)` : ignore les compteurs 0, appelle `LoaderCard.build_card(card_id)` (alias résolus), sépare les `PlayerRole` dans `availables_roles`, ignore les ids inconnus (affiche la liste `skipped`), mélange le deck ; `start_game(game_id, host_pseudo)` : vérifie hôte/statut, résout `custom_deck` puis `preset_id`, crée des `BotPlayer` (type par défaut ou repli `random` si inconnu) ou des `Player` avec `WebIO()`, instancie `Game`, `game_save`, `mark_playing`, `game.first_round()` ; `get_game`, `end_game(game_id)` (supprime la partie du store). |
| `backend/store.py` (65 lignes) | Stockage **en mémoire** : `_rooms: dict[str, dict]` et `_games: dict[str, Game]` ; `room_save` met `updated_at` (UTC) ; `room_get`/`room_delete` passent la clé en majuscules ; `rooms_open()` filtre `status == "waiting"` et `len(players) < max_players` ; `game_save` met `game.updated_at` ; `game_get`, `game_delete`. |
| `backend/cleanup.py` (88 lignes) | `ROOM_TTL = 10*60` (10 min), `GAME_TTL = 5*60*60` (5 h, docstring corrigée), `CHECK_INTERVAL = 60` s ; `start_cleanup_worker()` lance un `threading.Thread` daemon idempotent ; `_cleanup_once` supprime salles et parties expirées ; journalisation par `logging` (`logger.info`/`logger.error`). |
| `backend/webSocket.py` (15 lignes) | `init_socketio(sio)` conserve l'instance ; `broadcast_game(game)` boucle sur les joueurs et émet `game_update` avec `game.to_dict(viewer=player.name)` dans la room `player_{player.name}_{game.id}`. |

### 4.3 Moteur de jeu (`backend/core/`)

148 fichiers Python dans `backend/core/` (dont 129 dans `backend/core/cards/`).

| Élément | Détail vérifié |
|---|---|
| `backend/core/Game.py` (835 lignes) | Enums `TurnState` (`PIOCHE`, `POSE`, `IN_DISCARDING`, `IN_PLACING`), `GameModes` (`CLASSIC`, `RIVER`), `GameStateKey` (`CHANCE`, `ARC_EN_CIEL`, `NB_CARDS_DISCARD`, `NB_CARDS_PLACED`) ; constantes `HISTORY_SIZE = 5`, `NB_CARD_RIVER = 3` ; décorateurs `validate_player`, `validate_phase`. `Game.__init__` attribue les rôles (`_attribute_roles`), distribue 5 cartes par joueur, initialise pioche/défausse/centre/rivière/historique (les cartes `InstantPlayedCard` sont posées directement). `first_round()` applique `role.do_receive_action`. `to_dict(viewer)` sérialise joueurs (main révélée seulement pour `viewer`), `deck_count`, `discard_count` (liste sérialisée de la défausse), `current_player`, `center_cards_played`, `history`, `game_state`, `game_mode`, `river_deck`, `turn_state`, `last_discard`, `finished`, `winners`, `ranking`. `draw_card_from_deck` en phase `PIOCHE` déclenche `end_game()` quand la pioche est vide (sauf si le joueur doit skip un tour, cas où `skip_turn` reste possible) ; `end_game()` est **idempotent**, calcule le classement trié par smiles décroissants (nom, `is_bot`, `bot_type`) et les gagnants ex æquo, passe `finished=True` et ajoute « Partie terminée : pioche vide » à l'historique. Actions : `skip_turn`, `draw_card_from_deck`, `draw_card_from_river`, `draw_card_from_discard`, `discard_card_from_hand`, `discard_job_card`, `discard_wedding_card`, `discard_adultery_card`, `place_card`, `finish_turn`, `bet_on_casino`, `use_role_power`, `stop_arc_en_ciel` ; gestion des éphémérides (`get_ephemeride`, `set_ephemeride`), des modes (`change_game_mode`), de l'arc-en-ciel, de la chance et des poses/défausses multiples dans `next_turn`. La distribution sur pioche vide ne lève pas (retour propre, partie non terminée). |
| `backend/core/Player.py` (340 lignes) | `Player(name, id, interface)` : `hand`, `power`, `job`, `skip_turn`, `groupe` indexé par les 10 `PlayedCardGroup`, `cards` (id → carte posée), `role` ; `to_dict(reveal_hand=False)` ; `get_smiles()` somme les smiles des cartes posées ; `get_max_hand_card()` (5 par défaut, ±1 selon `ADD_1_HAND_CARD`/`SUB_1_HAND_CARD`) ; `get_power()` combine pouvoirs du joueur, adultère (`CAN_FLIRT_WITH_WEDDING`), métier et rôle ; `get_study_level()` ; helpers `is_wedding`, `is_adultery`, `get_hand`, `get_wedding`, `get_adultery`, `get_available_salaries` ; `remove_card`/`move_placed_cards`. |
| `backend/core/PlayerCardGroup.py` (72 lignes) | Enum `PlayedCardGroup` à 10 valeurs : `vie_personnelle`, `children`, `animals`, `vie_professionnelle`, `salaries`, `salaries_used`, `acquisitions`, `special`, `other`, `hardship` ; `get_card_on_play_group`, `get_card_groups` (un salaire appartient à `salaries` et `salaries_used`), `groupe_to_dict`. |
| `backend/core/Power.py` (54 lignes) | Enum `Power` à 51 valeurs (pouvoirs de cartes, rôles, maléfices, contraintes de pose, dont `HAS_DONE_ATTENTAT`, `NO_BURNOUT`, `NO_DIVORCE`, `CAN_BE_BURN_OUT`, `CHILDREN_PROTECTED`). |
| `backend/core/FlirtPlaces.py` (17 lignes) | Enum `FlirtPlaces` à 12 lieux (bar, boîte de nuit, cinéma, internet, parc, manif, bibliothèque, restaurant, théâtre, zoo, hôtel, camping). |
| `backend/core/JobStatus.py` (6 lignes) | Enum `JobStatus` : `INTERIMERE`, `FONCTIONNAIRE`, `RIEN`. |
| `backend/core/Observator.py` (10 lignes) | Classe minimale `Observator` contenant une `interface` (aucune utilisation trouvée dans les routes). |
| `backend/core/BotPlayer.py` (30 lignes) | Sous-classe `Player` avec `is_bot = True`, `bot_type` (défaut `random` ou `interface.bot_type`), `BotIO()` par défaut ; `to_dict` ajoute `is_bot` et `bot_type`. |
| `backend/core/roles/` | `PlayerRole` (base) + 10 rôles : `Ange`, `Chasseur`, `Demon`, `Fee`, `LoupGarou`, `Magicien`, `Mutant`, `Sirene`, `Sorciere`, `Vampire`. `PlayerRole` : `img_path`, `extention`, `powers`, `is_used`, `can_be_attribute`, `can_use_instant_power`, `apply_instant_power`, `get_power`, `to_dict`, `get_card_rule`. |
| `backend/core/cards/` | `Card.py` (`Card.to_dict` expose `id`, `name`, `type`, `mro`, `image_path`, `smiles`, `description`, `is_protected`), `CardAttributes.py` (`Extention`, `CanBeUseOnAcquisition`, etc.), `LoaderCard.py` (registre), `cardCatalog.py` (catalogue). Familles de cartes : `acquisitions/` (dont `potions/`, `objets_magiques/`), `animals/`, `ephemerides/` (5 cartes + base), `hardships/` (dont `Malefices/`), `other/`, `personnals/`, `professionnals/`, `specials/` (18 cartes + base `SpecialCard`). |
| `backend/core/cards/cardCatalog.py` (353 lignes) | `CATALOG` = **213 entrées** `{id, label, category:[type1, type2]}` ; `TYPE1_ORDER = ["Base", "Extension simple", "Girl-Power", "Apocalypse", "Fantastique"]`. Répartition `type1` : Base 97, Girl-Power 57, Fantastique 59, Extension simple 0, Apocalypse 0. Répartition `type2` : Métiers 60, Enfants 19, Flirts & Mariages 19, Spéciales 18, Acquisitions 15, Épreuves 15, Objets Magiques 12, Potion 11, Animaux 11, Rôles 10, Maléfices 10, Éphéméride 5, Salaires 4, Études 2, Autres 2. Fonctions `get_catalog`, `get_catalog_by_category`, `get_catalog_nested`. |
| `backend/core/cards/LoaderCard.py` (559 lignes) | `_REGISTRY` = **213 clés** (fabriques `lambda → Card` ou `PlayerRole`), compteur `_uid()` global pour les ids d'instance ; `_CATALOG_ID_ALIASES` = **11 entrées** (`roles_ange`…`roles_chasseur` ↔ `roles__*` et `girl_power` ↔ `gril_power`) résolues dans `build_card(card_id)` et `is_known_card_id` ; `build_card(card_id)` retourne `None` si inconnu ; `get_catalog_image_map()` (cache `lru_cache`) retourne **213** couples `card_id → image_path` (l'image de `malefice__cas_burnas` pointe désormais vers `img/hardship_cards/malefis/casburnas.png`, fichier présent ; toutes les images du catalogue existent sous `static/`). |

### 4.4 Contrat `UserIO` et implémentations (`backend/userIo/`)

| Fichier | Symboles et comportement vérifié |
|---|---|
| `interface.py` (110 lignes) | Enum `IOType` à **9 valeurs** : `SALARY_SELECTOR`, `CARD_BROWSER`, `SHOW_HAND`, `CARD_PICKER`, `PLAYER_PICKER`, `ERROR_LABELLING`, `TROC_CHOICE`, `HAND_REORDER`, `CHOICE` (`HARDSHIP_TARGET` morte supprimée). Classe abstraite `UserIO` à **15 méthodes abstraites** : `choice`, `reorder_hands`, `ask_role`, `ask_cards`, `ask_player`, `ask_card`, `erreur_detiquetage_interface`, `ask_troc`, `ask_salaries`, `show_cards`, `show_players_hand`, `submit`, `submit_indices`, `submit_dismiss`, `submit_hands`. |
| `web.py` (213 lignes) | `WebIO(UserIO)` : `pending` dict (envoyé au frontend via `/pending`), file `gevent.queue.Queue`, `TEMPS_ATTENTES = 0.5` ; `choice`, `reorder_hands`, `ask_cards`, `ask_player`, `ask_card`, `ask_role`, `erreur_detiquetage_interface`, `ask_troc`, `ask_salaries`, `show_cards`, `show_players_hand` publient un `pending` puis bloquent sur `_queue.get()` ; `submit`, `submit_indices`, `submit_dismiss`, `submit_hands` alimentent la file ; journalisation par `logger` (plus de `print`). |
| `botIO.py` (319 lignes) | `BotIO(UserIO)` aléatoire : `MAX_TURN_STEPS = 64`, `MAX_MULTI_ACTIONS = 3` ; `play_turn` boucle sur les phases ; `_do_draw` (30 % de tenter la défausse si jouable, 50 % de piocher en rivière si mode `RIVER`, sinon carte aléatoire du deck) ; `_do_place_or_discard` (carte jouable au hasard, sinon défausse) ; `_do_multi` (jusqu'à 3 actions de pose/défausse puis `finish_turn`) ; réponses aléatoires aux questions (`choice`, `ask_cards`, `ask_player`, `ask_card`, `ask_role`, `erreur_detiquetage_interface`, `ask_troc`) ; `ask_salaries` privilégie une carte gratuite, puis un sous-ensemble de somme exacte, sinon accumulation jusqu'au coût ; `show_cards`/`show_players_hand`/`submit*` sans effet. |
| `learningBotIO.py` (1118 lignes) | `LearningBotIO(BotIO)` : `DEFAULT_ALPHA = 0.05`, `FINAL_GAMMA = 0.9`, `SAVE_INTERVAL_SECONDS = 30.0`, `MAX_EPISODE_TRANSITIONS = 4000`. Politique epsilon-greedy sur les prédictions du `LearningModel` partagé ; traits d'état stables et publics (phase, mode, taille de main en buckets, pioche/défausse, smiles propres, écart de smiles, rang, tours à passer) et traits d'action (type, identité de carte `classe|image`, classe, smiles, valeur de salaire, groupe, joueabilité) — **aucune information cachée** (pas de main adverse ni d'ordre de pioche) ; jointure `state|action`. `play_turn` prend un snapshot de smiles ; `observe_turn_end(player, game)` calcule une récompense de façonnage `clamp(delta propres/20, -1, 1) - clamp(delta meilleur adversaire/20, -1, 1)`, met à jour les transitions du tour, incrémente les compteurs de tour et sauvegarde au plus toutes les 30 s ; `finish_episode(player, game, final_reward=None)` calcule la récompense finale (`1.0` si propres smiles > meilleur adversaire, `0.25` en égalité, sinon `-0.5 - 0.5 * clamp(écart/50, 0, 1)`), applique une décote `gamma ** elapsed` aux transitions de l'épisode, enregistre l'épisode, vide l'épisode et force la sauvegarde ; `bind_model`, `force_save`. En web, `finish_episode` est appelée une seule fois par interface lors de la fin de partie via `_close_learning_episodes` (`routes/game.py`). |
| `learningModel.py` (224 lignes) | `MODEL_VERSION = 1`, `DEFAULT_MODEL_PATH = saves/learning_bot_model.json`. `LearningModel` : bandit linéaire (`predict` somme `poids * valeur` ; `update` : `w += alpha * (reward - prediction) * x`), compteurs `episodes`, `turns`, `updates`, `last_saved`, drapeaux `dirty`/`_revision` ; sauvegarde **atomique** (fichier temporaire dans le même dossier, `fsync`, `os.replace`) ; `load` tolérant (absent, JSON corrompu ou version non supportée → poids vides + avertissement) ; singleton `get_shared_model(path=None)` / `reset_shared_model`. **Limite 6.8 conservée à la demande** : `save()` construit le payload avant de mettre à jour `last_saved`, donc le fichier contient la valeur **précédente** de `last_saved`. |

### 4.5 Routes HTTP et événements Socket.IO

Total vérifié : **33 routes HTTP** (2 dans `app.py`, 9 dans `routes/hub.py` sous préfixe `/hub`, 22 dans `routes/game.py` sous préfixe `/game`) et **3 événements Socket.IO**.

**`app.py`**

| Méthode | Chemin | Handler | Rôle |
|---|---|---|---|
| GET | `/` | `root` | Redirige vers `hub.index` (`/hub/`). |
| GET | `/healthz` | `healthz` | Contrôle de santé : JSON `{"status": "ok"}`, HTTP 200. |

**`routes/hub.py` (Blueprint `hub_bp`, préfixe `/hub`)**

| Méthode | Chemin | Handler | Rôle / garde |
|---|---|---|---|
| GET, POST | `/hub/` | `index` | Affiche accueil + salles ouvertes (`get_open_rooms()` = salles `waiting` avec place) ; POST `action=create` crée une salle et redirige vers le lobby ; POST `action=join` rejoint une salle (redirect `/game/<id>` si partie `playing` vivante et joueur déjà inscrit, sinon lobby ; erreur « Partie introuvable ou expirée. » si partie absente). |
| POST | `/hub/observe/<game_id>` | `observe` | Vérifie l'existence de la partie, enregistre `session['pseudo']` et `session['observing_game_id']`, redirige vers `/game/<game_id>/observe/<premier_joueur>`. |
| GET | `/hub/lobby/<game_id>` | `lobby` | Affiche le lobby (redirige vers `/game/<game_id>` si déjà `playing`) ; fournit presets, types de bots, catalogue + images du catalogue à l'hôte. |
| POST | `/hub/lobby/<game_id>/add-bot` | `lobby_add_bot` | Hôte uniquement (403/404/400) ; valide `bot_type` dans `BOT_INTERFACES` ; ajoute `{name, is_bot, bot_type}` avec nom préfixé (`Bot`, `Bot IA Facile`, `Bot IA Moyenne`, `Bot IA Experte`) ; JSON `{slot, bot_type}` (le champ `slot` envoyé par le client n'est pas utilisé). |
| POST | `/hub/lobby/<game_id>/remove-bot` | `lobby_remove_bot` | Hôte uniquement ; retire le bot par nom. |
| GET | `/hub/lobby/<game_id>/status` | `room_status` | JSON `{status, players, max_players, host}` ou 404 `not_found` ; polling client toutes les 2 s. |
| POST | `/hub/lobby/<game_id>/preset` | `choose_preset` | Hôte uniquement via `set_preset` ; redirige vers le lobby avec message d'erreur éventuel. |
| POST | `/hub/lobby/<game_id>/custom-deck` | `custom_deck` | Attend JSON `{"deck": {card_id: count}}` ; hôte uniquement, salle `waiting` ; valide ids/quantités/plafond via `set_custom_deck` ; renvoie `{"ok": true}` ou 400 JSON explicite (403 non-hôte, 404 salle inconnue). |
| GET | `/hub/lobby/<game_id>/leave` | `leave` | Retire le pseudo de la session et de la salle, redirige vers `/hub/`. |

**`routes/game.py` (Blueprint `game_bp`, préfixe `/game`)**

| Méthode | Chemin | Handler | Rôle / garde |
|---|---|---|---|
| POST | `/game/start` | `start` | Pseudo requis ; applique `preset_id` du formulaire si fourni ; appelle `start_game` ; planifie les bots (`_schedule_bots`) ; redirige vers `/game/<game_id>`. |
| GET | `/game/<game_id>` | `play` | Redirige vers l'accueil si partie absente ; retire `observing_game_id` ; redirige si le pseudo n'est pas joueur ; rend `board.html`. |
| GET | `/game/<game_id>/observe/<player_name>` | `board_as` | Réservé aux participants ou sessions observatrices (`observing_game_id == game.id`), sinon redirection accueil avec erreur ; rend `board-observer.html` pour la perspective du joueur ciblé ; positionne `session['observing_game_id']` ; 404 si joueur inconnu. |
| GET | `/game/<game_id>/state` | `state` | 404 si partie absente ; session observatrice → `game.to_dict(viewer=None)` (aucune main) ; tiers → 403 JSON `Accès refusé.` ; participant → `game.to_dict(viewer=pseudo)`. |
| POST | `/game/<game_id>/draw` | `draw` | Pioche dans la pioche (garde observateur 403). |
| POST | `/game/<game_id>/draw-discard` | `draw_discard` | Pioche/joue la dernière carte de la défausse (garde observateur 403). |
| POST | `/game/<game_id>/draw-river` | `draw_river` | Pioche une carte de la rivière par `card_id` (garde observateur 403). |
| POST | `/game/<game_id>/place` | `place` | Pose une carte de la main par `card_id` (garde observateur 403). |
| POST | `/game/<game_id>/discard` | `discard` | Défausse une carte de la main par `card_id` (garde observateur 403). |
| POST | `/game/<game_id>/discard-job` | `discard_job_route` | Démissionne d'un métier (garde observateur 403). |
| POST | `/game/<game_id>/discard-wedding` | `discard_wedding_route` | Divorce volontairement (garde observateur 403). |
| POST | `/game/<game_id>/discard-adultery` | `discard_adultery_route` | Supprime volontairement son adultère (garde observateur 403). |
| POST | `/game/<game_id>/skip` | `skip` | Passe un tour disponible (garde observateur 403). |
| POST | `/game/<game_id>/finish-turn` | `finish_turn` | Termine une séquence `IN_PLACING`/`IN_DISCARDING` (garde observateur 403). |
| GET | `/game/<game_id>/pending` | `pending` | Renvoie `{"pending": ...}` de l'interface du joueur de session, `null` si partie absente ou session observatrice, 403 JSON pour un tiers sans session joueur. |
| POST | `/game/<game_id>/submit-indices` | `submit_indices` | Transmet `indices` (liste) à `interface.submit_indices` (garde observateur 403). |
| POST | `/game/<game_id>/dismiss` | `dismiss` | Transmet la fermeture d'overlay de consultation (garde observateur 403). |
| POST | `/game/<game_id>/submit` | `submit` | Transmet `index` (choix simple) (garde observateur 403). |
| POST | `/game/<game_id>/submit-hands` | `submit_hands` | Transmet `hands` (réorganisation des mains) (garde observateur 403). |
| POST | `/game/<game_id>/stop-arc-en-ciel` | `stop_arc_en_ciel` | Arrête l'arc-en-ciel en cours (garde observateur 403). |
| POST | `/game/<game_id>/bet-on-casino` | `bet_on_casino` | Mise un salaire au casino (garde observateur 403). |
| POST | `/game/<game_id>/use-role-power` | `use_role_power` | Utilise le pouvoir éphémère du rôle (garde observateur 403). |

Les routes d'action vérifient la garde observateur (`403`), puis la fin de partie (`400` JSON `{"ok": false, "error": "La partie est terminée."}`), et `_action_response` diffuse l'état (`broadcast_game`), clôt les épisodes IA (`_close_learning_episodes`, une seule fois par interface) si la partie est finie, sinon replanifie les bots si le joueur courant est un bot, et renvoie `{ok, state}` ou `{ok: false, error, state?}` (HTTP 400). La garde observateur `_observer_readonly(game)` teste `session.get('observing_game_id') == game.id` et renvoie HTTP 403 `{"ok": false, "error": "Mode observateur : lecture seule."}`. Hors des routes, `_run_bot_turns` (greenlet, borne `_MAX_BOT_TURNS = 50`) joue les tours des bots : `broadcast_game`, pause `gevent.sleep(0.5)`, `interface.play_turn`, hook optionnel `observe_turn_end(player, game)`, `broadcast_game` ; si la pioche est vide en phase `PIOCHE` sans skip, elle appelle `end_game()`, diffuse et clôt les épisodes IA.

**Événements Socket.IO (`register_socket_events` dans `routes/game.py`)**

| Événement | Handler | Comportement |
|---|---|---|
| `connect` | `on_connect` | Journalise la connexion. |
| `disconnect` | `on_disconnect` | Journalise la déconnexion. |
| `join` | `on_join` | Données `{game_id, pseudo}` ; n'accepte qu'un participant avec sa propre session (`session['pseudo'] == pseudo`) ou une session observatrice de la partie (`session['observing_game_id'] == game.id`) pour un joueur existant ; sinon ignore sans `join_room` ni émission. Autorisé : rejoint les rooms `player_{pseudo}_{game_id}` et `game_id`, puis émet `game_update` au client (`request.sid`) avec `game.to_dict(viewer=None)` pour une session observatrice (aucune main) ou `game.to_dict(viewer=pseudo)` pour un participant authentique. |

### 4.6 Frontend

**Templates (`templates/`)** — 13 fichiers HTML : 4 pages + 9 overlays.

| Fichier | Détail vérifié |
|---|---|
| `index.html` (176 lignes) | Accueil : création de partie (pseudo, nombre de joueurs), rejoindre par code, liste des parties ouvertes (`get_open_rooms()`), bouton Observer, lien vers le lobby. Styles locaux `css/fonts.css`, `css/light-mode/index.css` (+ `dark-mode/index.css` via switcher), `<theme-switcher>`. |
| `lobby.html` (638 lignes) | Salle d'attente : code, slots joueurs/bots (sélecteur de type de bot + retrait), barre de progression, choix preset ou deck personnalisé (overlay avec onglets catalogue, recherche, vignettes, compteurs), bouton lancer, polling `/status` toutes les 2 s. Styles locaux `fonts.css`, `light-mode/lobby.css` (+ `dark-mode/lobby.css`), `<theme-switcher>`. |
| `board.html` (410 lignes) | Plateau : main, zone centrale, rangées par joueur (`vie-perso`, `vie-pro`, `acquisitions`, `malus`, `cartes-utilisees`), rôle, pioche/défausse/rivière, boutons `Passer le tour`, `Arrêter l'arc-en-ciel`, `Terminer le tour`, sidebar État du jeu / Scores / Historique, `#card-animation-layer`, `#io-overlay`, `#result-overlay` (résultat/classement) et inclusion des 9 overlays ; charge `protected-cards.js`, **`static/vendor/socket.io.min.js` (Socket.IO 4.7.5 local)**, `IO/io-core.js` (module), `board.js`, `card-play-animation.js`, `components/theme-switcher.js`, `board-stream.js`, `css/fonts.css`, `css/light-mode/board.css` et `window.PLAYER_NAME = {{ pseudo|tojson }}`. |
| `board-observer.html` (148 lignes) | Étend `board.html` ; barre observateur avec pastilles de changement de joueur ; définit `window.IS_OBSERVER = true`, `window.IS_MY_TURN = false`, `window.PSEUDO = "{{ pseudo }}"` (joueur observé), `window.GAME_ID`, `window.PLAYER_NAME = null` ; même pile de scripts que `board.html` (Socket.IO local). |
| `overlays/*.html` (9 fichiers) | `salary-selector.html`, `card-browser.html`, `show-hand.html`, `card-picker.html`, `player-picker.html`, `card-detail.html`, `error-labelling.html`, `hand-reorder.html`, `choice.html` ; chacun charge sa feuille `css/light-mode/overlays/<nom>.css` (réécrite vers `dark-mode` par le switcher) ; les 9 feuilles existent dans les deux thèmes. |

**JavaScript (`static/js/`, 19 fichiers)**

| Fichier | Rôle vérifié |
|---|---|
| `components/card-game.js` (360 lignes) | Web Component `<game-card>` (enregistré via `customElements.define`, exposé `window.GameCard`) ; attributs `card-id`, `name`, `type`, `image`, `smiles`, `value`, `context`, `face-down`, `size`, `clickable`, `selectable`, `selected` ; `GameCard.create(card, opts)` ; rendu de l'image `${window.BASE_URL}/static/${image}` ; émet `card-click` (`detail` : id, name, type, smiles, value, image, context, raw). |
| `components/theme-switcher.js` (79 lignes) | Web Component `<theme-switcher>` ; thèmes `light-mode`/`dark-mode`, clé `app-theme`, réécriture des href des `<link rel="stylesheet">`, événement `themeChanged`. |
| `IO/io-core.js` (156 lignes) | Module d'entrée : importe `card-game.js` et les handlers ; expose `window.openCard(card, context)` ; polling `GET /game/{GAME_ID}/pending` (500 ms, garde anti-course `pollGeneration`) ; route les réponses vers les handlers enregistrés ; `submit`, `submitIndices`, `submitDismiss`, `submitHands`, `submitErrorLabelling`. |
| `IO/io-registry.js` (8 lignes) | Registre `registerHandler(kind, fn)` / `getHandler(kind)`. |
| `IO/handlers/` (11 fichiers) | Handlers enregistrés : `card-detail` (utilisé par `window.openCard`), `salary-selector`, `card-browser`, `show-hand`, `card-picker`, `player-picker`, `error-labelling`, `troc-choice`, `hand-reorder`, `choice` (10 clés) ; `card-actions.js` est un utilitaire de mapping `CARD_ACTIONS` / `EP` (endpoints `place`, `discard`, `discardJob`, `discardWedding`, `discardAdultery`, `draw`, `drawRiver`, `drawDiscard`, `betOnCasino`, `useRolePower`), non enregistré comme handler. `troc-choice` réutilise l'overlay `card-detail` avec boutons Troquer/Garder. |
| `board.js` (449 lignes) | Actions : `drawCard`, `skipTurn`, `stopArcEnCiel`, `finishTurn`, `playCard`, `discardCard` ; `window.updateBoard(state)` reconstruit main, cartes posées par catégorie, pioche/défausse/rivière, rôle, scores, historique, boutons, statut, affiche l'overlay de résultat/classement (`#result-overlay`) quand `state.finished`, et déclenche `CardPlayAnimation` ; `window.updateBoard` défini ; `renderHistory` ; clic sur `.clickable-card` ou événement `card-click` → `window.openCard` ; neutralise les actions si `window.IS_OBSERVER` ou partie finie. |
| `board-stream.js` (28 lignes) | Connexion Socket.IO (`io({ path: BASE_URL + '/socket.io/' })`), émission `join` avec `{game_id, pseudo}`, écoute `game_update` → `window.updateBoard(state)`. |
| `card-play-animation.js` (750 lignes) | `window.CardPlayAnimation` (`beforeUpdate`/`afterUpdate`) ; détection des cartes nouvellement jouées par catégorie, animation de vol (clone `GameCard`, 650 ms, 3 animations max), pulse/row, `prefers-reduced-motion` respecté. |
| `protected-cards.js` (143 lignes) | Ajoute `protected` aux `<game-card>` et `data-protected="true"` aux `.game-card` selon `is_protected` ; `MutationObserver` pour les cartes ajoutées dynamiquement. |

**Variables globales JS utiles (vérifiées)**

- `window.BASE_URL` : injecté par `app.py` (`BASE_URL` env) dans `board.html`, `lobby.html` (et les URLs `url_for` du reste).
- `window.PSEUDO` : pseudo du joueur connecté sur `board.html` ; sur `board-observer.html`, pseudo du joueur **observé** (`player_name`).
- `window.IS_MY_TURN` : booléen initial injecté par le template, recalculé dans `updateBoard` (`!window.IS_OBSERVER && current_player.name === window.PSEUDO`).
- `window.IS_OBSERVER` : `true` uniquement dans `board-observer.html` (non défini sur `board.html`).
- `window.GAME_ID` : identifiant de la partie.
- `window.updateBoard(state)` : point d'entrée de rafraîchissement du plateau.
- Autres globales exposées : `window.openCard`, `window.GameCard`, `window.CardPlayAnimation`, `window.skipTurn`, `window.stopArcEnCiel`, `window.finishTurn`, `window.playCard`, `window.discardCard`, `window.PLAYER_NAME` (pseudo sur `board.html`, `null` sur `board-observer.html`, lu par `hand-reorder.js`).

**CSS (`static/css/`, 28 fichiers)**

- Racine (2) : `card-animation.css` (106 lignes), `fonts.css` (163 ; polices locales `static/fonts/`, aucune Google Fonts).
- `light-mode/` (13) : `board.css` (587), `index.css` (472), `lobby.css` (890), `theme-switcher.css` (163) et 9 feuilles `overlays/` (`card-browser`, `card-detail`, `card-picker`, `choice`, `error-labelling`, `hand-reorder`, `player-picker`, `salary-selector`, `show-hand`).
- `dark-mode/` (13) : `board.css` (468), `index.css` (473), `lobby.css` (892), `theme-switcher.css` (163) et les 9 feuilles `overlays/` correspondantes (toutes présentes, y compris `choice`, `error-labelling`, `hand-reorder`).

### 4.7 Contenus, règles et données

| Élément | État vérifié |
|---|---|
| Catalogue vs registre | 213 entrées de catalogue, 213 clés de registre, cohérence via 11 alias **résolus dans `build_card`/`is_known_card_id`** : tous les ids du catalogue (y compris `roles_*` et `girl_power`) s'instancient. |
| Images | **213 images résolues sur 213** (table `get_catalog_image_map()`), toutes présentes sous `static/` ; `malefice__cas_burnas` pointe vers `img/hardship_cards/malefis/casburnas.png`. |
| Presets (`preset/`) | 4 fichiers JSON : `standard` (id `standard`, label `🎮 Base`, 97 clés, **200 cartes**, description mise à jour mentionnant les cartes spéciales), `girl-power` (id `girl-power`, label `Girl Power`, 154 clés, **259 cartes construites**), `fantastique` (id `fantastique`, label `Fantastique`, 156 clés, **260 cartes** dont 250 cartes + 10 rôles), `tests` (id `tests`, **23 cartes**, une clé parasite `"c'est la v1": 0`). Les presets référencent les ids du registre pour les rôles/maléfices/objets/potions/éphémérides, tandis que le deck personnalisé utilise indifféremment les ids du catalogue ou les alias. |
| `data/cards.json` | **Supprimé** (ancien legacy de 130 entrées, aucune référence dans le code). |
| `saves/` | Dossier vide au moment de la rédaction ; le modèle IA est créé à l'entraînement dans `saves/learning_bot_model.json` (ou chemin `--model`). Les tests redirigent le modèle partagé vers un dossier temporaire et n'écrivent pas dans `saves/`. |
| Règles et notes | Pas de page d'aide/règles intégrée ; sources : `README.md` (notes Attentat + lien PDF), docstrings et `get_card_rule()` des cartes. Les notes de bugs de l'ancien `test.py` sont converties en tests de régression (`tests/test_cards_t3.py`). |

### 4.8 Bots et IA

| Élément | Détail vérifié |
|---|---|
| `BotIO` | Bot aléatoire (voir §4.4), borné (`MAX_TURN_STEPS = 64`, `MAX_MULTI_ACTIONS = 3`), sans état persistant. |
| `BOT_INTERFACES` (`backend/game.py`) | 4 types : `random` → `BotIO`, `learning_easy` → `LearningBotIO(epsilon=0.30, bot_type="learning_easy")`, `learning_medium` → `LearningBotIO(epsilon=0.12, ...)`, `learning_expert` → `LearningBotIO(epsilon=0.03, ...)`. `DEFAULT_BOT_TYPE = "random"`. Libellés lobby (`BOT_TYPE_LABELS`) : `Aléatoire`, `IA Facile`, `IA Moyenne`, `IA Experte` ; préfixes de noms : `Bot`, `Bot IA Facile`, `Bot IA Moyenne`, `Bot IA Experte`. Repli sur `random` si type inconnu dans `start_game`. |
| `LearningBotIO` | Politique epsilon-greedy sur traits état × action, sans information cachée ; récompense de façonnage à chaque tour via `observe_turn_end` (appelée par `_run_bot_turns` dans le jeu web uniquement ; les simulations `bots.py` n'appellent que `finish_episode`, d'où `stats.turns` à 0 dans leurs JSON) ; récompense finale + décote gamma 0.9 dans `finish_episode` (appelée par `bots.py` en fin de simulation et en web via `_close_learning_episodes` lors de la fin de partie) ; sauvegarde throttlée 30 s et forcée en fin d'épisode. |
| `LearningModel` | Bandit linéaire partagé par processus, JSON versionné (`version: 1`), sauvegarde atomique, chargement tolérant aux fichiers corrompus, singleton `get_shared_model`. Écrit dans `saves/learning_bot_model.json` par défaut. Limite 6.8 conservée : `last_saved` reflète la sauvegarde précédente. |
| `bots.py` | CLI de simulation : `DEFAULT_GAMES = 1`, `DEFAULT_SAVE_EVERY = 10`, `MAX_TURNS = 300`, `MAX_STALLS = 3`, `MAX_ERRORS = 20`, `PRESET_PATH = "preset/standard.json"` (chemin relatif : lancer depuis la racine). Options : `--games`, `--bot1`/`--bot2` (parmi les 4 clés `BOT_INTERFACES`), `--seed`, `--model`, `--epsilon-start`/`--epsilon-end` (fournis ensemble, décroissance linéaire via `_epsilon_for_game`), `--save-every`. Crée `Bot-Alpha` et `Bot-Beta`, joue une `Game(id="SIM-001")`, s'arrête sur pioche vide en phase pioche sans skip, blocage (`MAX_STALLS`), `MAX_TURNS` ou `MAX_ERRORS` ; affiche scores/vainqueur/historique ; appelle `finish_episode` pour chaque interface IA ; sauvegarde le modèle tous les K parties et à la fin. Le contournement runtime `_apply_vengeance_workaround()` a été retiré (Vengeance importe `Hardship` au runtime). |

---

## 5. Exploitation

### 5.1 Prérequis constatés

- Python du venv : `.venv/bin/python` (Python 3.10.12), virtualenv déjà présent.
- Node.js présent : `node --version` → `v18.20.8` (utilisé par la CI pour `node --check`).
- Paquets installés dans `.venv` : Flask 3.1.2, Flask-SocketIO 5.5.1, python-socketio 5.14.3, gevent 26.5.0, gevent-websocket 0.10.1, eventlet 0.40.3, matplotlib 3.10.7, python-dotenv 1.2.2, Werkzeug 3.1.3, **pytest 9.2.0**.
- Aucun accès réseau nécessaire côté navigateur : Socket.IO 4.7.5 est servi localement (`static/vendor/socket.io.min.js`) et les polices sont locales (`static/fonts/`, `static/css/fonts.css`).

### 5.2 Installation

Depuis la racine `/home/dr/Bureau/projet_perso/smile_life` :

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`requirements.txt` épingle les 9 dépendances (dont `gevent` et `pytest`).

### 5.3 Configuration

- Copier `.env.example` vers `.env` et renseigner les variables (lues par `config.py`) :
  - `SECRET_KEY` : **obligatoire hors DEBUG** (sinon `create_app()` lève `RuntimeError`) ; en DEBUG, repli sur `dev-secret-key` avec avertissement ;
  - `DEBUG` : `false` par défaut (production : Werkzeug non autorisé, CORS même origine par défaut) ;
  - `BASE_URL` : vide (racine), `/app` (sous-chemin) ou URL complète ;
  - `HOST` / `PORT` : `0.0.0.0` / `5000` par défaut ;
  - `CORS_ORIGINS` : origines Socket.IO séparées par des virgules, ou `*` (déconseillé en production ; `*` par défaut en DEBUG si vide) ;
  - `LOG_LEVEL` : niveau `logging` (`INFO` par défaut).
- `BASE_URL` est injecté dans les templates (`inject_base_url`) ; les scripts JS l'utilisent via `window.BASE_URL`.
- `GET /healthz` renvoie `{"status": "ok"}` (HTTP 200) pour les sondes de santé.
- `Dockerfile` fourni : image Python 3.10-slim, variables par défaut ci-dessus, `SECRET_KEY` à passer à l'exécution (`docker run -e SECRET_KEY=...`).

### 5.4 Lancement

```bash
.venv/bin/python app.py
```

- Serveur : `socketio.run(app, debug=app.config['DEBUG'], host=app.config['HOST'], port=app.config['PORT'], allow_unsafe_werkzeug=debug)` ; en production (`DEBUG=false`), `SECRET_KEY` requis et `allow_unsafe_werkzeug=False`.
- Accès : `http://localhost:5000/` redirige vers `http://localhost:5000/hub/` ; santé : `/healthz`.
- Le worker de nettoyage (`cleanup.start_cleanup_worker`) démarre avec l'application (TTL salle 10 min, partie 5 h, vérification toutes les 60 s).
- Les logs applicatifs passent par `logging` (format horodaté, niveau `LOG_LEVEL`) ; `bots.py` conserve ses sorties `print` CLI.

### 5.5 Commandes bots / entraînement

Toujours depuis la racine (le preset est ouvert en chemin relatif) :

```bash
# Partie bot aléatoire contre bot aléatoire (défaut : 1 partie)
.venv/bin/python bots.py

# 5 parties random vs random, graine fixe
.venv/bin/python bots.py --games 5 --bot1 random --bot2 random --seed 42

# IA moyenne contre random, modèle temporaire, exploration décroissante, sauvegarde tous les 2 parties
.venv/bin/python bots.py --games 5 --bot1 learning_medium --bot2 random --seed 42 \
  --model /tmp/opencode/model.json --epsilon-start 0.4 --epsilon-end 0.1 --save-every 2

# IA experte contre IA facile, modèle temporaire
.venv/bin/python bots.py --games 10 --bot1 learning_expert --bot2 learning_easy \
  --model /tmp/opencode/model2.json --save-every 5
```

Types disponibles : `random`, `learning_easy`, `learning_medium`, `learning_expert`. Sans `--model`, le modèle partagé est lu/écrit dans `saves/learning_bot_model.json`. `--epsilon-start` et `--epsilon-end` doivent être fournis ensemble. Les scripts d'analyse ponctuelle peuvent être placés sous `/tmp/opencode/` (hors dépôt).

### 5.6 Tests et vérifications

- **Suite pytest présente** : `tests/` (77 tests, 11 modules + `conftest.py`/`helpers.py`) couvre fin de partie/classement, cartes T3 (Étoile Filante, Médium, Divorce, Burn-out, Chance, Attentat/Légion, Vengeance), Alcatras/maléfices immunisés/Prison (`test_alcatras_malefices.py`), Bandit/Gourou (`test_bandit_gourou.py`), catalogue/images/alias/presets T4, validation deck, routes T2/T5 (reprise, observateur, tiers, Socket.IO), lobby/bots, templates/thème T6, config/`healthz` T1 et nettoyage legacy T7.
- Exécution locale (sans écriture dans `saves/`) :

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m compileall -q app.py config.py bots.py backend routes
node --check static/js/board.js
node --check static/js/board-stream.js
node --check static/js/card-play-animation.js
node --check static/js/components/theme-switcher.js
```

- CI GitHub Actions : `.github/workflows/ci.yml` (sur `push`/`pull_request`, Python 3.10 + Node 18 : `compileall`, `pytest -q`, `node --check`). Limite : pas de test navigateur/E2E (le JS est seulement vérifié syntaxiquement et les templates par assertions HTML).

### 5.7 Avertissements pour un déploiement production

- **Secret** : `SECRET_KEY` doit être défini dans l'environnement (ou passé à `create_app`) hors DEBUG ; sans lui, `create_app()` refuse de démarrer (`RuntimeError`). En DEBUG uniquement, repli `dev-secret-key`.
- **Debug** : `DEBUG=false` par défaut ; `allow_unsafe_werkzeug` n'est activé qu'en DEBUG. Ne jamais déployer avec `DEBUG=true`.
- **CORS** : par défaut `CORS_ORIGINS=None` en production (même origine) ; restreindre explicitement les origines si le front est séparé ; `*` est journalisé comme avertissement.
- **Stockage** : salles et parties sont en mémoire (`backend/store.py`), mono-processus ; toute perte/redémarrage efface l'état, et plusieurs instances ne partagent pas l'état. La reprise d'une partie en cours ne vaut que tant que la partie vit dans ce processus.
- **Pas de persistance** des parties, salles, historiques ni comptes ; le seul fichier écrit est le modèle IA (`saves/learning_bot_model.json`) à l'entraînement ou lors des hooks IA.
- **Nettoyage** : salles supprimées après 10 min d'inactivité, parties après 5 h, vérification toutes les 60 s ; ne remplace pas une persistance.
- **Déploiement** : `Dockerfile` (mono-processus gevent), CI `.github/workflows/ci.yml`, healthcheck `/healthz`, dépendances épinglées, Socket.IO et polices servis localement (aucun CDN requis). Pas de `docker-compose` ni de configuration nginx fournie ; `ProxyFix` est configuré pour un proxy amont.
- **Sécurité des sessions** : pseudo stocké en session Flask, aucune authentification ni compte ; une session connaissant le code `game_id` et le pseudo d'un joueur déjà inscrit peut reprendre son siège (`POST /hub/` action `join` sur une partie `playing`, redirigé vers `/game/<id>`) et agir à sa place. `POST /hub/observe/<game_id>` suivi de `/game/<id>` permet aussi d'ouvrir le plateau joueur (le pseudo saisi étant alors repris en session) ; il ne s'agit donc pas d'une simple lecture seule.
- **Logs** : `logging` horodaté piloté par `LOG_LEVEL` ; `bots.py` conserve ses `print` CLI.

---

## 6. Limites et éléments manquants constatés (factuel)

Les points corrigés lors de la mise à jour 2026-12-27 (fin de partie/classement, cartes Étoile Filante/Médium/Divorce/Burn-out/Chance/Attentat/Vengeance, catalogue/images/alias/presets, validation du deck, `data/cards.json` et `test.py` supprimés, logs `print` applicatifs, configuration `config.py`/`/healthz`/CORS, tests/CI/Dockerfile, thème sombre, accueil `rooms_open()`, `IOType.HARDSHIP_TARGET`, docstring `cleanup.py`, `window.PLAYER_NAME`, reprise intra-processus, gardes observateur HTTP et observateur Socket.IO (`viewer=None` dans `join`)) ne figurent plus ci-dessous ; les limites restantes sont :

1. **Persistance, comptes et reconnexion durable** : salles et parties vivent en mémoire (`backend/store.py`), mono-processus, et disparaissent au redémarrage ou après expiration (`ROOM_TTL`/`GAME_TTL`). Le pseudo est mémorisé dans la session Flask sans mot de passe ni compte ; la reprise d'une partie `playing` (`join_room` → `/game/<id>`) ne fonctionne que pour un joueur déjà inscrit et tant que la partie vit dans ce processus ; aucune reconnexion après redémarrage/expiration, aucun historique de compte.
2. **`last_saved` du modèle IA (point 6.8, exclu à la demande)** : `LearningModel.save()` construit le payload avant d'actualiser `last_saved` ; le fichier JSON contient donc la date de la sauvegarde précédente. Conservé comme limite connue.
3. **Deck personnalisé trop petit au démarrage** : la validation vérifie ids, quantités et plafond, mais pas le minimum de cartes requis par la distribution initiale (`Game.__init__` pioche 5 cartes par joueur ; un deck insuffisant, ex. 1 carte pour 2 joueurs, lève `IndexError` au lancement). À contrôler dans `start_game`/validation.
4. **Observabilité et évaluation du bot IA** : seuls les compteurs JSON du modèle (`episodes`, `turns`, `updates`) et le résumé CLI `bots.py` ; pas de tableau de bord, de métriques de victoire en ligne, de planification d'entraînement ni de suivi par type de bot. `finish_episode` est appelé en web depuis la fin de partie, mais la sauvegarde reste throttlée (30 s).
5. **Règles et aide non intégrées** : pas de page d'aide dans l'application ; sources partielles (`README.md` encore écrit comme notes de bugs Attentat, docstrings/`get_card_rule()`). Le preset `tests` contient encore une clé parasite `"c'est la v1": 0`.
6. **Tests et frontend** : la suite `tests/` (77 tests) couvre moteur, cartes, catalogue, validation deck, routes/observateur/Socket.IO, config, templates et legacy ; pas de test navigateur/E2E ni de test des animations/overlays en conditions réelles, le JS étant vérifié par `node --check` et les templates par assertions HTML. L'écran de résultat existe (`#result-overlay`, `board.js`) mais n'est validé que par le code et les tests de template.
7. **Accessibilité / mobile** : pas d'audit responsive/clavier/lecteur d'écran ; plateau à dimensions fixes et `overflow: hidden`, overlays larges. Le thème sombre est désormais complet (pages + 9 overlays).
8. **Performances** : `Game.to_dict` sérialise tout l'état pour chaque joueur à chaque diffusion (`broadcast_game` boucle sur les joueurs), polling `/pending` toutes les 500 ms, images statiques sans en-têtes de cache explicites.
9. **Dépendance `matplotlib`** : requise dans `requirements.txt` uniquement pour des imports inutilisés `from matplotlib.style import available` dans `LassoMagique.py` et `LampeMagique.py` ; à retirer avec l'import pour alléger l'image.

---

## 7. Éléments manquants / points d'amélioration priorisés

### 7.1 Tableau P1 / P2

Aucun point P0 restant après les corrections 2026-12-27 (fin de partie, tests/CI, configuration/secret/logs, dépendances épinglées, Docker/healthcheck).

| Prio | Point | Preuves dans le code | Impact | Effort | Première action concrète |
|---|---|---|---|---|---|
| **P1** | Persistance durable, comptes et reprise après redémarrage | `store.py` en mémoire (`_rooms`, `_games`) ; pseudo en session Flask sans auth ; reprise `playing` limitée au processus courant ; TTL cleanup | Perte des parties au redémarrage/expiration ; pas de compte ni d'historique | L | Abstraire le stockage (SQLite/Redis) derrière `room_*`/`game_*`, ajouter comptes/jetons et restauration du plateau après reconnexion. |
| **P1** | Règles et aide du jeu intégrées | `README.md` (notes Attentat + lien PDF), docstrings/`get_card_rule` ; pas de page d'aide ; `preset/tests` clé parasite | Nouveaux joueurs non autonomes, règles non consultables dans l'application | M | Ajouter une page d'aide/règles (route + template) liée depuis accueil/lobby et nettoyer le preset `tests`/README. |
| **P1** | Observabilité et évaluation du bot IA | Compteurs JSON du modèle + résumé CLI `bots.py` ; pas de tableau de bord ni de métriques en ligne ; `finish_episode` appelé en web mais sauvegarde throttlée | Progression de l'IA et taux de victoire en ligne non mesurables | M | Structurer les logs/métriques (taux de victoire par type, smiles moyens), exposer les stats (route admin), planifier l'entraînement hors ligne. |
| **P1** | Robustesse du démarrage sur deck personnalisé | `set_custom_deck` valide ids/quantités/plafond mais pas le minimum de cartes ; `Game.__init__` pioche 5 cartes/joueur (IndexError si deck trop court) | Erreur serveur possible au lancement d'une partie avec un deck trop petit | S | Refuser dans `start_game`/`_validate_custom_deck` un deck dont le total est inférieur à `5 × nb_joueurs` (et vérifier les rôles) ; test de régression. |
| **P2** | Correction 6.8 : `last_saved` du modèle IA | `LearningModel.save()` sérialise `last_saved` avant de l'actualiser | Date de sauvegarde décalée d'une sauvegarde dans le JSON | S | Construire le payload avec l'horodatage courant ou mettre à jour `last_saved` avant sérialisation. |
| **P2** | Performances | `Game.to_dict` sérialise tout l'état et toutes les cartes pour chaque joueur (`broadcast_game`) ; images sans cache explicite ; polling `/pending` toutes les 500 ms | Charge CPU/réseau en parties longues ou nombreuses ; latence mobile | M | Profiler `to_dict`/`broadcast_game`, mutualiser les données communes, ajouter `Cache-Control`/hash sur `static/img`, espacer le polling adaptatif. |
| **P2** | Accessibilité et mobile | Plateau `overflow: hidden` + dimensions fixes (`board.css`), overlays larges ; pas d'audit clavier/lecteurs d'écran ni de test navigateur | Expérience dégradée sur petits écrans et en accessibilité | M | Audit responsive (media queries), focus clavier des overlays, tests navigateur/E2E des overlays et animations. |
| **P2** | Allègement des dépendances | `matplotlib==3.10.7` requis uniquement pour `from matplotlib.style import available` inutilisé dans `LassoMagique.py` et `LampeMagique.py` | Image Docker et installation plus lourdes | S | Supprimer les imports inutilisés et retirer `matplotlib` de `requirements.txt` ; reconstruire/tester. |
| **P2** | Pistes produit (non présentes aujourd'hui) | Aucun code pour : comptes utilisateurs, chat, revanche/rematch, tutoriel interactif, statistiques de joueur, invitations (lien/ami), i18n | Fonctionnalités attendues pour une version publique | L | Prioriser un backlog produit (comptes + historique d'abord, puis tutoriel, chat, rematch, stats, invitations, i18n) et les spécifier hors de ce document. |

### 7.2 Ordre conseillé

1. **P1** : persistance/comptes, robustesse deck personnalisé, règles/aide intégrées, observabilité IA.
2. **P2** : correction 6.8, performances, accessibilité/mobile et E2E, allègement `matplotlib`, pistes produit.

---

## 8. Annexes

### 8.1 Glossaire

| Terme | Définition dans le projet |
|---|---|
| **Smiles** | Score d'un joueur, somme des `get_smiles()` des cartes posées (`Player.get_smiles`). Critère de comparaison dans `bots.py` et la récompense finale de l'IA. |
| **Pioche / pose** | Phases du tour (`TurnState.PIOCHE`, `TurnState.POSE`) : piocher une carte (deck, défausse ou rivière) puis poser/défausser une carte de la main ; ordre inversé par `Power.AVEUGLEMENT`. |
| **Éphéméride** | Carte posée au centre (`Ephemeride`) modifiant les règles en cours de tour (Éclipse, Équinoxe, Lune Bleue, Lune Rouge, Pleine Lune) ; `Game.get_ephemeride`. |
| **Hardship / maléfice** | Cartes épreuves (`HardshipCard`) et maléfices (`MaleficeCard`) qui pénalisent le joueur ; groupe `PlayedCardGroup.HARDSHIP`. Les maléfices refusent en amont toute cible portant `Power.NO_MALEFICES_EFFECT` (`MaleficeCard.can_be_targeted`, motif « Aucune cible valide : les adversaires sont immunisés aux maléfices. » si tous les adversaires sont immunisés) ; Alcatras accorde `Power.CAN_BE_JAILED` (requis par `Prison`, préservé pour un Bandit à la défausse d'Alcatras) ; `Prison` retire jusqu'à 2 cartes aléatoires de la main puis repioche 2 (mains < 2 sécurisées) et fait passer 3 tours. |
| **Overlay** | Fenêtre modale du frontend dédiée à une interaction `UserIO` (choix, sélection, consultation, réorganisation, étiquetage, troc), déclenchée par le polling de `/pending` ; templates dans `templates/overlays/`. |
| **Snapshot d'état** | Résultat de `Game.to_dict(viewer=...)` : état complet sérialisé (joueurs, mains révélées pour le seul viewer, cartes posées, centre, défausse, rivière, historique, compteurs, `finished`, `winners`, `ranking`), diffusé par Socket.IO (`game_update`) et renvoyé par `_action_response`. |
| **Rivière** | Mode `GameModes.RIVER` : 3 cartes visibles (`river_deck`, `NB_CARD_RIVER = 3`) piochables via `/draw-river`, activé/désactivé par l'éphéméride `LuneBleu`. |
| **Rôle** | Carte `PlayerRole` attribuée aux joueurs (`_attribute_roles`) avec pouvoir permanent (`powers`) et pouvoir éphémère (`can_use_instant_power`/`apply_instant_power`). |
| **Présets / deck personnalisé** | JSON dans `preset/` (`standard`, `girl-power`, `fantastique`, `tests`) ou dictionnaire `{card_id: count}` saisi dans le lobby ; le deck personnalisé prime sur le preset. |
| **Bot** | Joueur `BotPlayer` piloté par un `UserIO` non humain (`BotIO` ou `LearningBotIO`), ajouté par l'hôte dans le lobby. |
| **Pending** | Dictionnaire `WebIO.pending` publié pour le joueur humain en attente de réponse ; lu par le frontend toutes les 500 ms via `GET /game/<id>/pending`. |
| **Session observateur** | Session marquée par `session['observing_game_id']` lors de `board_as`/`observe` ; l'UI est passive (`window.IS_OBSERVER = true`) ; les POST d'action renvoient 403, `/state` ne révèle aucune main et `/pending` renvoie `null` ; `join` renvoie `game.to_dict(viewer=None)` (aucune main dans `game_update`) ; `board_as` est réservé aux participants ou sessions observatrices. |

### 8.2 Flux résumés (noms réels vérifiés)

**Joueur humain**

```text
Navigateur -> Flask : GET /hub/  (accueil, liste des salles)
Navigateur -> Flask : POST /hub/ (action=create ou action=join)
Flask -> Navigateur : 302 /hub/lobby/{game_id}
Hôte -> Flask : POST /game/start (game_id, preset_id éventuel) -> 302 /game/{game_id}
Navigateur -> Flask : GET /game/{game_id}  (board.html + window.*)
Navigateur -> Socket.IO : join {game_id, pseudo} sur room player_{pseudo}_{game_id}
Flask -> Socket.IO : game_update (Game.to_dict(viewer=pseudo))
Navigateur -> Flask : POST /game/{game_id}/draw | place | discard | skip | finish-turn | use-role-power | ...
Flask -> Socket.IO : broadcast_game -> game_update aux rooms player_{pseudo}_{game_id}
Navigateur -> Flask : GET /game/{game_id}/pending (toutes les 500 ms)
Navigateur -> Flask : POST /game/{game_id}/submit | submit-indices | submit-hands | dismiss
```

**Bot**

```text
Action joueur (POST) ou /game/start -> _action_response / start
  -> _schedule_bots(game_id) -> gevent.spawn(_run_bot_turns)
_run_bot_turns (borne 50 tours) :
  broadcast_game -> gevent.sleep(0.5) -> player.get_interface().play_turn(player, game)
  -> observe_turn_end(player, game) (hook optionnel du LearningBotIO)
  -> broadcast_game
Fin de tour -> tour suivant ; si joueur non-bot -> arrêt de la boucle
Pioche vide en PIOCHE sans skip -> end_game() -> broadcast_game -> _close_learning_episodes()
(Fin de partie web : fin de partie -> finish_episode() une fois par interface IA ;
 entraînement hors ligne : bots.py -> simulate() -> finish_episode() -> LearningModel.flush())
```

**Observateur**

```text
Navigateur -> Flask : POST /hub/observe/{game_id}
Flask : session['observing_game_id'] = game_id -> 302 /game/{game_id}/observe/{player_name}
Navigateur -> Flask : GET /game/{game_id}/observe/{player_name}  (board-observer.html)
  garde participant ou session observatrice ; window.IS_OBSERVER=true, window.IS_MY_TURN=false, window.PSEUDO=player_name
Navigateur -> Socket.IO : join {game_id, pseudo=player_name} -> game_update (viewer=None, aucune main)
Navigateur -> Flask : GET /game/{game_id}/state -> aucune main ; GET /pending -> {"pending": null}
Navigateur -> Flask : POST /game/{game_id}/<action> -> 403 JSON (lecture seule)
Navigateur -> Flask : GET /game/{game_id} -> retour plateau participant, observing_game_id effacé
```

### 8.3 Check-list de mise à jour du document

1. **Compteurs** : recomputer le catalogue (`len(CATALOG)`), le registre (`len(_REGISTRY)`), les alias, la table d'images (`len(get_catalog_image_map())`), les presets (`load_presets()` / `_build_cards`) et signaler tout écart.
2. **Routes** : relire les décorateurs `@*_bp.route` et `@sio.on` (`routes/hub.py`, `routes/game.py`, `app.py`), mettre à jour chemins, méthodes, gardes et nombre total.
3. **Fichiers** : vérifier `find` (templates, `static/js`, `static/css`, `presets`, `saves`, `data`) et les lignes de `requirements.txt`/`.env.example`/`.gitignore`.
4. **Bots/IA** : vérifier `BOT_INTERFACES`, `BOT_TYPE_LABELS`, constantes de `learningBotIO.py`/`learningModel.py`/`bots.py` (epsilons, gamma, récompenses, options CLI, chemin du modèle).
5. **Limites et améliorations** : retirer des §6/§7 tout point corrigé, requalifier les priorités, vérifier que les pistes produit restent confinées au §7.
6. **Exploitation** : vérifier versions du venv, présence de `pytest`/`gevent`, commandes `bots.py`, état de `saves/` et avertissements de production.
7. **Tests et CI** : lancer `.venv/bin/python -m pytest -q`, `compileall` et les `node --check` listés dans `.github/workflows/ci.yml` ; garder la limite 6.8 documentée tant qu'elle n'est pas corrigée.
8. **Propreté** : ne pas committer de secrets ; vérifier `git status --short` avant et après mise à jour (ne modifier que le document).
