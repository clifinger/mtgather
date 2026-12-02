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

```bash
git clone https://github.com/clifinger/mtgather && cd mtgather
echo "MTGA_LOG_DIR=$HOME/.local/share/mtga-standalone/pfx/drive_c/users/$USER/AppData/LocalLow/Wizards Of The Coast/MTGA" > .env
docker compose up -d --build
```

Open http://127.0.0.1:8010. Docker is the only requirement; the image carries Python, Django and
gunicorn, and the container comes back up on its own after a reboot.

Steam instead of a standalone install? Use
`$HOME/.local/share/Steam/steamapps/compatdata/2141910/pfx/drive_c/users/steamuser/AppData/LocalLow/Wizards Of The Coast/MTGA`.
On Windows, `%USERPROFILE%\AppData\LocalLow\Wizards Of The Coast\MTGA`. Give the folder, not the
file.

Then in Arena: Options, View Account, tick `Detailed Logs (Plugin Support)`, restart the game.
Without it the log has no game states and the timeline stays empty. Open the Collection and Decks
screens once so the app can read your cards and lists.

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

## Reading the log's blind spots

Arena never says who a removal spell targets, and gives tokens a numeric name id. Two tricks make
the timeline usable anyway. When a permanent leaves the battlefield during another player's
resolution, it is attached to that spell as its target, which covers destroy, exile, bounce and
sacrifice. Tokens get a label built from what the log does carry: power, toughness, subtype, so you
read `2/2 Zombie token` instead of `card #1132669`.

Nothing is ever lost either: every log version is archived in `data/logs` before import,
`manage.py rebuild` replays all of them, and `manage.py history export backup.json` writes the whole
database as portable JSON you can restore on a fresh install.

## Card names in French and Spanish

Card names follow the interface language. The English name is always in the database; French and
Spanish printed names come from Scryfall (`printed_name`) and are stored per card. Switching the
language and refreshing shows the localized names in the timeline, the deck page and the card lists.

```bash
docker compose exec mtgather python manage.py localize_cards --lang fr --limit 400
docker compose exec mtgather python manage.py localize_cards --lang es --limit 400
```

Each run fills the next batch of untranslated cards, so calling it a few times covers a collection.

## TODO

- [ ] Target detection for spells that never touch a permanent: counterspells, discard, pump.
- [ ] Token names from Arena's own data files instead of the power/subtype label.
- [ ] One-pass localization of the whole collection instead of batched runs.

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
