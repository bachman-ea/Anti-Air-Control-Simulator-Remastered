# Anti-Air Control Simulator Remastered

An arcade 2D air-defense radar simulator built with Python and Pygame.

Monitor the radar sweep, track incoming civilian and military flights, check the live **NO-FLY LIST**, radio civilian violators to turn back, or launch interceptor missiles against hostile targets.

## Requirements & Setup

- Python 3.10+ (tested on Python 3.12)
- `pygame >= 2.6.0`

```bash
pip install -r requirements.txt
python main.py
```

Run with debug hotkeys enabled without holding `Shift`:

```bash
python main.py --debug
```

Run smoke tests:

```bash
python -m unittest discover -s tests -v
```

## How to Play

1. **Radar Sweep:** Aircraft appear on the radar only after the rotating sweep line detects them.
2. **NO-FLY LIST (right panel):** Rules follow the format `COUNTRY.TYPE.ZONE`:
   - `COUNTRY`: `DE`, `IT`, `PT`, `SI`, `FR`, `CZ`, `RF`, `UK`, `BY`, `TY`, `AZ`, `KZ`
   - `TYPE`: `CIVIL`, `ARMY`, or `ALL`
   - `ZONE`: `ALL` (entire radar) or `CNR` (inner ring)
3. **Identification & Radio (`Alt`, 3s cooldown):**
   - Violators are **not** highlighted with a red circle automatically — you must check the **NO-FLY LIST** and hail targets via radio (`Alt`).
   - If a plane matches an active rule and refuses to cooperate (or is `ARMY`), radar marks it with a **red circle** (`HOSTILE` / `REFUSED`).
   - If a plane matches a **`CNR`** rule while still **outside** the central ring on an intersecting path, hailing it attempts a course warning: if accepted, it reroutes around the center (`REROUTED`, `+30` pts on safe exit); if refused (`REFUSED`), it becomes an authorized red-ring target immediately.
   - `CIVIL` violators inside an active zone may accept an **RTB** (return-to-base) order (`+30` pts on exit).
4. **Predictive Interception:**
   - Press `Space` to launch a missile that computes a straight-line lead intercept point against the target's velocity vector.
   - Press `RMB` near a missile to detonate it manually.

### Scoring

| Event | Points |
| --- | --- |
| Violator turns back (`RTB`) or reroutes around `CNR` (`REROUTED`) | `+30` |
| Military violator shot down | `+25` |
| Civil violator shot down | `+10` |
| Legal flight exits safely | `+10` |
| Violator escapes | `-25` |
| Wrong shootdown (`CIVIL` / `ARMY`) | `-25` / `-60` |

## Controls

| Key / Input | Action |
| --- | --- |
| `Left Click (LMB)` | Select plane on radar |
| `Space` | Launch interceptor missile at selected plane |
| `Right Click (RMB)` | Detonate missile near cursor |
| `Left / Right Alt` | Radio selected plane (identify / warn `CNR` / `RTB`, 3s cooldown) |
| `H` | Toggle in-game controls & rules overlay |
| `M` | Mute / unmute audio |
| `Esc` | Pause / Resume (shows mission stats) |
| `F5` | Restart mission |
| `Shift+R` / `Shift+D` / `Shift+S` | Debug: add rule / remove rule / spawn plane |

## License

GNU General Public License v3.0 — see [LICENSE](LICENSE).
