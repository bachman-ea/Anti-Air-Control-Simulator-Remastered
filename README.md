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

1. **Radar Sweep & 360° Airspace:** Aircraft enter from any angle around the circular map perimeter (`MAP_RADIUS = 265`) and become visible once detected inside the `245 px` phosphor radar sweep. `CIVIL` flights appear as squares and `ARMY` jets as directional triangles with `COUNTRY·SPD` data tags.
2. **NO-FLY LIST (right panel):** Rules follow the format `[+]COUNTRY.TYPE.ZONE[>SPEED]`:
   - `COUNTRY`: `DE`, `IT`, `PT`, `SI`, `FR`, `CZ`, `RF`, `UK`, `BY`, `TY`, `AZ`, `KZ`, or `*` (all countries)
   - `TYPE`: `CIVIL`, `ARMY`, or `ALL`
   - `ZONE`: `ALL` (entire radar) or `CNR` (inner ring)
   - `>SPEED`: optional minimum speed threshold (e.g. `>12` flags aircraft with `speed >= 0.12`, matching the `V` telemetry)
   - `+` prefix (`ALLOW`): allied green-corridor exception that overrides matching `DENY` rules
   - **Baseline doctrine:** `*.ARMY.CNR` is always active (military flights are barred from the central ring unless exempted by an `ALLOW` corridor).
   - **Scenarios & Fairness:** Rules evolve through logical scenarios (country escalations, center exercises, allied corridors, speed limits). Newly added rules blink with `*` and include a 7-second exit grace period for aircraft already airborne.
3. **Identification & Radio (`Alt`, 3s cooldown):**
   - Violators are **not** highlighted with a red circle automatically — you must check the **NO-FLY LIST** and hail targets via radio (`Alt`).
   - If a plane matches an active rule and refuses to cooperate (or is `ARMY`), radar marks it with a **red circle** (`HOSTILE` / `REFUSED`).
   - If a plane matches a **`CNR`** rule while still **outside** the central ring on an intersecting path, hailing it attempts a course warning: if accepted, it reroutes smoothly around the center back toward its border destination (`REROUTED`, `+30` pts on safe exit); if refused (`REFUSED`), it becomes an authorized red-ring target immediately.
   - `CIVIL` violators inside an active zone may accept an **RTB** (return-to-base) order (`+30` pts on exit).
4. **Predictive Interception & ARMY Countermeasures:**
   - Press `Space` to launch a missile that computes a straight-line lead intercept point against the target's velocity vector.
   - `ARMY` aircraft have finite countermeasure stores (**2 chaff**, **1 counter-missile**, **3 autocannon bursts**) with an **80% engagement chance**: once engaged, they fight to the last against **all incoming missiles** using afterburner break maneuvers, S-weave chaff evasion, head-on counter-missile launches, or animated autocannon tracer bursts.
   - Press `RMB` near a missile to detonate it manually (useful for timing blasts before countermeasures trigger or near evading targets).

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
