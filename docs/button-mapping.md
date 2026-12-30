# Button mapping — Mortal Kombat II arcade (Batocera)

The cabinet has **two DragonRise USB encoders** (one per player), each exposing a
joystick + **12 buttons**. Player 1 = blue, Player 2 = red. Both players use the
same layout.

![Button map](button-map.jpg)

> 🖨️ Printable one-page version: `python3 tools/make_cheatsheet.py <cabinet-ip>`.

## The control panel (per player)

Each side has **7 buttons** around the joystick. The artwork prints "BLOCK"
twice (above and below the centre button), but there is **one** BLOCK button. The
top button with the little player icon (🧍 / 🧍🧍) is **START**.

```
                 START
         HIGH PUNCH       HIGH KICK
                  BLOCK
         LOW PUNCH        LOW KICK
   RUN
   ( joystick on the left of the cluster )

   front lip:  [ 1 ] [ 2 ] [ 3 ]
```

The centre **OFF/ON** and **–VOL+** are hardware switches, not controller inputs.

## Mapping on the cabinet (applied 2026-10-22)

Measured by pressing every button with a logger on the encoder (Player 1,
`/dev/input/js0`); both encoders are wired the same and share one
`es_input.cfg` entry (`deviceGUID 03000000790000000600000010010000`).

| Physical button | Encoder input | Batocera (RetroPad) |
|-----------------|:---:|---------------------|
| HIGH PUNCH (upper-left)  | 3 | **Y** |
| HIGH KICK (upper-right)  | 2 | **B** |
| LOW PUNCH (lower-left)   | 1 | **A** |
| LOW KICK (lower-right)   | 0 | **X** |
| BLOCK (centre)           | 5 | **R1** |
| RUN (bottom)             | 4 | **L1** |
| START (top, player icon) | 9 | **START** |
| Front 1                  | 6 | **SELECT** (insert coin) |
| Front 2                  | 7 | **HOTKEY** |
| Front 3                  | 8 | **R2** (spare) |

The front row was fixed on 2026-10-22: before, HOTKEY and SELECT were both on
Front 3, so "Front 2 + START" did nothing. A second, garbled DragonRise entry
(buttons on the stick axes) was also removed from `es_input.cfg`.

**Why the corner letters are not the textbook Y X / B A square:** Mortal Kombat
1/2/3 and UMK3 have their own MAME button configs
(`/userdata/saves/mame/mame2003-plus/cfg/mk*.cfg`, set up in 2024) built on these
letters. Moving the letters would scramble MK's punches and kicks, so they stay.
If you ever do re-run the controller wizard, redo the MK button setup afterwards
(**Hotkey + B** → MAME menu → Controls).

**The mapping is locked.** `es_input.cfg` is immutable on the cabinet
(`chattr +i`), so Batocera's *Configure a controller* screen can still be
opened but can't save anything, and games always get this mapping. To change it
on purpose: `ssh root@<cabinet-ip> chattr -i
/userdata/system/configs/emulationstation/es_input.cfg`, run the wizard, then
`chattr +i` again. `restore.sh` unlocks and relocks it by itself.

## Hotkey combos & exit (Batocera defaults on this cabinet)

Read from the cabinet's `retroarch/retroarchcustom.cfg`. Hold **HOTKEY**, then:

| HOTKEY + … | Action |
|------------|--------|
| **START**  | **Exit game** → arcade menu |
| **Y** (High Punch) | Save state |
| **X** (Low Kick)   | Load state |
| **A** (Low Punch)  | Reset game |
| **B** (High Kick)  | RetroArch menu |
| stick **←/→**      | Rewind / Fast-forward |
| stick **↑/↓**      | Save slot + / − |

**Exit to the arcade menu:**
* From a game: **HOTKEY + START**.
* From Kodi music: **SELECT** (front) → power menu → **Exit**, or tap **Stop** on
  the phone remote (`http://<cabinet-ip>:8081/`).

## Kodi music navigation

**START toggles the song list.**

* **In the visualizer:** **START** (or any corner button) opens the **song list**.
* **In the song list:** joystick ↑/↓ to choose, **any corner button** plays it,
  **START** goes back to the visualizer.
* **L1 / R1** (Run / Block) skip tracks, everywhere.
* To leave the music: front **SELECT** → power menu → **Exit**.

START is reliable because Kodi and Batocera read it from the same encoder input: the
button that starts your games is START in Kodi too. The corner buttons carry different
letters in Kodi and Batocera, so in the song list they all do the same thing (play).
See [`kodi-playlist-fix.md`](kodi-playlist-fix.md).
