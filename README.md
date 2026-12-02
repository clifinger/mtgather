# MTG Gather

**Your MTG Arena games, in a database you own.**

Every match you play writes a `Player.log` line or two on your disk. MTG Gather reads it and turns
those lines into something you can actually learn from: a turn by turn timeline of both players,
the deck you played, the cards you saw, and the wildcards sitting in your account.

No overlay. No account. No telemetry. One container, one SQLite file, and your history stays on
your machine even if you wipe Arena tomorrow.

![Dashboard](docs/screenshots/dashboard.png)

## What you get

**A timeline that shows the whole table, not just your half.** Every land, creature, spell, damage
point and death, ordered by turn and split between you and the opponent. Hover a card name and the
real card appears under your cursor.

![Timeline](docs/screenshots/timeline.png)

**Your decks, exactly as Arena has them.** The app reads the deck lists from the log, matches each
finished game to the list you played, and shows what you own and what is still missing in wildcards.

![Deck](docs/screenshots/deck.png)

**Your account, tracked over time.** Gold, gems, vault progress and the four wildcard counters, read
from `InventoryInfo` on every import.

**A match list you can filter.** Wins, losses, and the voided games where nobody won because the
client died or the opponent never showed up. Void games never pollute your win rate.

![Matches](docs/screenshots/matches.png)

Mobile included, because checking your last game from the couch should not need a desktop.

<p><img src="docs/screenshots/dashboard-390.png" width="390" alt="Dashboard on mobile"></p>

**English by default, French and Spanish one click away.** The switch sits in the navbar; your
choice sticks in a cookie.

## Run it

Docker is the only requirement. The image carries Python, Django and gunicorn.

### 1. Point it at your log

`Player.log` sits inside the game folder. Give the folder that contains it, not the file.

| Install | Folder |
|---|---|
| Steam or Proton | `~/.local/share/Steam/steamapps/compatdata/2141910/pfx/drive_c/users/steamuser/AppData/LocalLow/Wizards Of The Coast/MTGA` |
| Standalone or Heroic prefix | `<prefix>/drive_c/users/<user>/AppData/LocalLow/Wizards Of The Coast/MTGA` |
| Windows | `%USERPROFILE%\AppData\LocalLow\Wizards Of The Coast\MTGA` |

Put it in a `.env` next to `docker-compose.yml`:

```
MTGA_LOG_DIR=/home/you/.local/share/mtga-standalone/pfx/drive_c/users/you/AppData/LocalLow/Wizards Of The Coast/MTGA
```

Compose mounts that folder read only at `/mtga` and sets `MTGATHER_LOG=/mtga/Player.log` in the
container. Without a `.env` it falls back to the path written in `docker-compose.yml`.

### 2. Build and start

```bash
docker compose up -d --build
```

Then open http://127.0.0.1:8010. First boot creates the database, runs migrations and imports what
the log already holds. The container is set to `restart: unless-stopped` and Docker starts with
your session, so it is up again after a reboot without you doing anything.

### 3. Enable detailed logs in Arena

In game: Options, View Account, tick `Detailed Logs (Plugin Support)`, restart Arena. Without that
setting the log has no game states and the timeline stays empty. You can confirm it in the log
itself, line 36 reads `DETAILED LOGS: ENABLED`.

Two screens are worth opening once: Collection fills `PlayerCards`, and Decks fills the deck lists.
Until you do, owned cards and deck lists stay empty, which also means no wildcard maths.

### Everyday commands

```bash
docker compose logs -f        # watch imports happen live
docker compose restart        # restart the app
docker compose up -d --build  # rebuild after a code change
docker compose down           # stop and remove the container
```

Your data lives in `./data`: `db.sqlite3` plus a copy of every imported log. Rebuild the container
as often as you want, the history stays put.

### Changed your log, or reinstalled the game

Point `MTGA_LOG_DIR` at the new folder and restart:

```bash
docker compose up -d
```

The watcher compares the path with the last one it used, stored in `data/state.json`. When it
differs it runs a full rebuild: every log it can find, including the archived copies in `data/logs`,
every match again, then every card name and image, the inventory and the deck lists. You can run
the same thing by hand:

```bash
docker compose exec mtgather python manage.py rebuild
```

A fresh database rebuilds on first start, so there is no separate setup step.

## How it works

Arena writes a Unity log with a nasty habit of repeating itself. Each game state message is a diff
keyed by `gameStateId`, and the same action shows up in message after message. Two details make the
whole thing readable:

- The `actions` array only holds your own actions plus the opponent's mana taps. The timeline
  therefore comes from zone changes instead: stack (`27`) for instants and sorceries, battlefield
  (`28`) for lands, creatures and other permanents, with `controllerSeatId` deciding the column.
- Your seat is read per match from `authenticateResponse.clientId` matched against
  `reservedPlayers`. Seats swap between games, and a hardcoded seat turns your wins into losses.

Damage comes from `AnnotationType_DamageDealt` (source, target, amount). Deaths come from
`AnnotationType_ZoneTransfer` with category `Destroy`, `SBA_Damage` or `Sacrifice`. A death gets its
own line only when nothing else explains it, so you do not read the same event twice. Names are
struck through from the death onward, and the losing side is struck on the final turn.

Deck assignment compares the cards seen in the match against every list in the log, keeping the
best overlap above 60 percent with at least three shared cards. Ties go to the deck you play most.

## Limits, honestly

- The opponent's targeting stays hidden. A removal spell shows its victim only once the creature
  actually leaves the battlefield.
- Tokens keep a numeric label. Arena gives them a name id that Scryfall does not always know, and
  guessing their name would be worse than showing a number.
- Matches played before detailed logs were on have no timeline. A deleted log cannot be rebuilt,
  which is why the app archives every log version it imports.

## Develop without Docker

```bash
mise install
mise run install
mise run dev
```

`mise run dev` runs the server on port 8010 and the log watcher together. Other tasks:
`mise run import`, `mise run resolve`, `mise run sync`, `mise run decks`.

Translations: `./.venv/bin/python manage.py makemessages -l fr -l es`, then `compilemessages`.

## License

MIT. See [LICENSE](LICENSE).
