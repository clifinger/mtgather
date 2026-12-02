# MTG Gather

Suivi local des parties MTG Arena, lu directement dans `Player.log`. Aucun overlay, aucune
injection dans le jeu, aucune donnée envoyée ailleurs : tout reste dans `db.sqlite3`.

## Installation

```bash
mise install
mise run install
```

Le projet utilise `uv` et `mise` (`pyproject.toml`, `mise.toml`).

## Lancement

```bash
mise run dev
```

Démarre le serveur sur http://127.0.0.1:8010 et, en parallèle, la surveillance du log :
dès que `Player.log` change, la version du fichier est archivée puis importée (parties,
déroulé, cartes vues, inventaire). Arrêter le serveur arrête la surveillance.

Tâches séparées :

| Tâche | Effet |
|---|---|
| `mise run watch` | surveille le log sans lancer le serveur |
| `mise run import` | import ponctuel des combats |
| `mise run resolve` | complète noms et images de cartes via Scryfall |
| `mise run sync` | lit inventaire, collection et decks |
| `mise run decks` | relit les listes de decks et attribue le deck joué |

## Docker (démarrage automatique)

```bash
docker compose up -d
```

Le conteneur sert l'app sur http://127.0.0.1:8010, importe les parties dès que le log change
et redémarre tout seul au boot du PC (politique `unless-stopped`, service Docker activé).

| Élément | Emplacement |
|---|---|
| base SQLite + archives de logs | `./data` (volume local, hors image) |
| log MTGA | monté en lecture seule sur `/mtga` |
| code | figé dans l'image, reconstruire après modification |

```bash
docker compose logs -f      # suivre les imports
docker compose restart      # redémarrer
docker compose down         # arrêter
docker compose up -d --build  # reconstruire après une modification du code
```

Si l'installation du jeu change de chemin, il faut ajuster le montage `volumes` dans
`docker-compose.yml`.

## Emplacement du log

| Installation | Chemin |
|---|---|
| Hors Steam (préfixe autonome) | `~/.local/share/mtga-standalone/pfx/drive_c/users/julien/AppData/LocalLow/Wizards Of The Coast/MTGA/Player.log` |
| Steam (préfixe Proton) | `~/.local/share/Steam/steamapps/compatdata/2141910/pfx/drive_c/users/steamuser/AppData/LocalLow/Wizards Of The Coast/MTGA/Player.log` |

Le jeu doit avoir **Detailed Logs (Plugin Support)** activé : sans cela le log ne contient
pas les états de jeu et le déroulé est vide. La première ligne utile du log est
`DETAILED LOGS: ENABLED`.

Le log est tronqué à chaque lancement du jeu. Chaque version distincte est copiée dans
`~/.local/share/mtgather/logs/` avant import, ce qui conserve l'historique même si le jeu
est désinstallé.

## Ce qui est lu

### Résultat

`finalMatchResult` donne le vainqueur en `winningTeamId`, mais pas la place du joueur local.
La place est déduite du log : `authenticateResponse.clientId` identifie le compte, la même
valeur apparaît en `userId` dans `reservedPlayers` avec son `systemSeatId`. Sans cette
déduction, une victoire au siège 2 est enregistrée comme défaite.

### Déroulé tour par tour

Le tableau `actions` ne contient que les actions du joueur local (et le mana adverse) : il
est inutilisable pour un déroulé complet. Le déroulé vient donc des transitions de zone des
objets de jeu :

- pile (`zoneId 27`) : sorts non-permanents → « Sort lancé » ;
- champ de bataille (`zoneId 28`) : terrain → « Terrain joué », créature → « Créature
  jouée », autre permanent → « Permanent joué » ;
- `controllerSeatId` attribue chaque événement à toi ou à l'adversaire.

Chaque message est un diff (`gameStateId` / `prevGameStateId`) et rejoue l'historique : le
dédoublonnage se fait par instance de carte, jamais par tour.

### Dégâts et morts

- `AnnotationType_DamageDealt` : `affectorId` (source), `affectedIds` (cibles), `damage`
  (montant). Une cible multiple produit une ligne par cible.
- `AnnotationType_ZoneTransfer` avec catégorie `Destroy`, `SBA_Damage` ou `Sacrifice` :
  mort d'une créature. La cible est barrée, l'adversaire vaincu l'est sur les lignes du
  dernier tour.

Une mort n'affiche pas de ligne dédiée quand elle est déjà expliquée : soit par le sort en
cours de résolution (`ResolutionStart` → mort → `ResolutionComplete`), soit par une ligne de
dégâts sur la même cible dans le même tour. L'événement reste en base avec `implicit=True`
pour barrer les noms, mais il n'apparaît pas dans le déroulé. Une ligne « Mort » ne subsiste
que si rien ne l'explique — cas typique d'un adversaire qui concède, signalé par un tag
« abandon adverse » à côté du résultat.

### Cartes vues

Comptées par instance (`set()` d'`instanceId`), jamais par occurrence : une carte jouée
quatre fois compte pour une.

### Inventaire, collection, decks

| Source | Contenu | Condition |
|---|---|---|
| `InventoryInfo` | or, gemmes, coffre, wildcards, piste | à la connexion |
| `PlayerCards` (`PlayerInventory.GetPlayerCardsV3`) | nombre d'exemplaires par carte | ouverture de l'écran Collection |
| `DeckGetDeckLists` | listes complètes des decks | ouverture de l'écran Decks |

Les deux premiers ne sont écrits que lorsque les écrans correspondants sont ouverts dans le
jeu : sans cela la collection reste vide. Les listes de decks (`DecksInternal`) sont
présentes dès que l'écran Decks a été ouvert une fois ; le deck joué est ensuite identifié
en comparant les cartes vues dans la partie aux listes, avec un seuil de 60 % de
correspondance et au moins 3 cartes communes.

## Modèle de données

| Modèle | Rôle |
|---|---|
| `Card` | carte Arena (`arena_id`), nom, type, couleurs, image Scryfall |
| `Deck` | deck (nom, identifiant Arena, couleurs, archétype) |
| `DeckCard` | liste du deck : carte et quantité |
| `Match` | partie : résultat, tours, vies, deck, source |
| `MatchCard` | carte vue dans une partie, avec le camp et le nombre d'exemplaires |
| `MatchEvent` | événement du déroulé : tour, camp, type, carte, cible, montant |
| `OwnedCard` | exemplaires possédés d'une carte |
| `InventorySnapshot` | relevé d'inventaire horodaté |

## Limites connues

- Les actions de l'adversaire ne sont visibles que par les zones : ses sorts sont lus à
  l'arrivée sur la pile ou le champ de bataille, pas son ciblage.
- Les jetons restent nommés « Jeton » : le log ne fournit qu'un identifiant numérique absent
  de Scryfall, impossible à nommer sans inventer.
- Une carte absente de Scryfall s'affiche « carte #identifiant ».
- Les parties importées avant l'activation des logs détaillés n'ont pas de déroulé
  récupérable, et un log supprimé ne peut pas être reconstitué.

## Vérifications

- Import d'un log de contrôle : actions dédoublonnées, tours attribués.
- Partie réelle : 31 événements, 9 tours, 2 morts, 9 dégâts, résultat et siège corrects.
- Rendu : captures 1440 et 390 px, aucun débordement horizontal, contrastes conformes.
