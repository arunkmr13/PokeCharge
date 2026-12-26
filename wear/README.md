# PokéCharge for Wear OS

PokéCharge on the Samsung Galaxy Watch 4 (and other Wear OS 4+ watches): a Pokémon watch face for the whole day, plus a companion app that keeps the charging screen on while the watch is on its charger.

| Module | What it is | Package |
|---|---|---|
| `:wear:face` | **PokéCharge watch face** (Watch Face Format v2, no code). Off the charger: the everyday Pokédex face. On the charger: the catch screen. | `dev.arun.chargecatch.watchface` |
| `:wear:sounds` | **PokéCharge Companion** app. Full-time charging screen and sound effects while charging. | `dev.arun.chargecatch.sounds` |

## What it does

**Everyday face (off the charger)**
- Date, battery % and large time.
- 3 info slots, defaulting to sunrise/sunset, steps and heart rate, plus a bottom slot for your next event. Change them in the watch's face editor.
- A **partner ball** that bobs and changes through the day: Quick Ball 5–11, Poké Ball 11–17, Dusk Ball 17–20, Moon Ball 20–5.
- A 60-dot ring showing **steps toward your daily goal**, in the partner ball's colour.
- Always On: the time, date, dimmed ring and a still ball.

**Charging (face and Companion)**
- A different ball every 5%, from the Poké Ball at 0% to the Miraidon Ball at 95%, and the Master Ball with **"Caught!"** at 100%.
- The ball wiggles every 3 seconds. The dot ring fills with the battery in the current ball's colour, and the next dot blinks.
- The **Companion** keeps this screen on for the whole charge. Samsung normally turns the screen off on the charger. It closes when you lift the watch off.
- Screen protection: the drawing shifts a few pixels every minute and dims after 10 minutes. Tap to brighten; tap again to go back to the watch face.
- Sounds: a catch sound plus 3 wobbles when the watch goes on the charger, and "caught" at 100%. They stay quiet in Do Not Disturb, Bedtime mode and vibrate/mute.

```
wear/
  balls.yaml                 ball order, 5% bands, colour overrides, partner balls
  tools/build_face.py        generates the face's res/ AND the companion's ball images + colours
  tools/make_public_sfx.py   synthesises the original public sounds
  tools/prep_sfx.py          converts YOUR clips for the personal build
  face/                      :wear:face   (resources only)
  sounds/                    :wear:sounds (Kotlin: overlay, foreground service, WorkManager)
    src/public/res/raw/      original sounds, committed
    sfx-local/res/raw/       your own clips, gitignored
  assets-src/balls/          your Poké Ball PNGs, gitignored
```

## Watch setup (one time)

1. **Developer options:** on the watch, go to Settings → About watch → Software and tap **Software version** 5 times.
2. **Wireless debugging:** go to Settings → Developer options and turn on **ADB debugging** and **Wireless debugging**. The Mac must be on the same Wi-Fi.
3. **Pair:** in Android Studio's Device Manager, click the Wi-Fi icon (*Pair devices using Wi-Fi*), then on the watch choose *Pair new device*.
4. **Samsung settings:**
   - Galaxy Wearable app → Watch settings → Battery → **Show charging info: Off**. Otherwise Samsung's charging screen covers PokéCharge.
   - Optional: Settings → Notifications → **Notification indicator: Off** (hides the orange dot).

## Build and install

From the project root, with Wireless debugging on:

```bash
ADB=~/Library/Android/sdk/platform-tools/adb
export ANDROID_SERIAL="$($ADB devices | sed -n '2p' | cut -f1)"

./gradlew :wear:face:installDebug
./gradlew :wear:sounds:installPublicDebug       # or installPersonalDebug for your own clips
```

Using the terminal is more reliable than ▶ for the face. Studio's ▶ often reports "Operation timed out" while trying to set a watch face as active.

**Then, once, grant the Companion its permissions** (Wear OS has no settings screen for these):

```bash
$ADB shell appops set dev.arun.chargecatch.sounds SYSTEM_ALERT_WINDOW allow
$ADB shell appops set dev.arun.chargecatch.sounds TURN_SCREEN_ON allow
$ADB shell dumpsys deviceidle whitelist +dev.arun.chargecatch.sounds
```

Repeat them only if you uninstall the Companion.

**Optional, personal build only:** show the charging screen and sounds only when the PokéCharge face is active, so other faces can show their own.

```bash
$ADB shell pm grant dev.arun.chargecatch.sounds android.permission.DUMP
```

This lets the Companion read the watch's system diagnostics, so the public build doesn't include it. To undo it, run the same command with `revoke` in place of `grant`.

**On the watch:**
- Long-press the face and pick **PokéCharge**. After an update, pick another face and then PokéCharge again to load the new version.
- Open **PokéCharge Companion** once and tap **Preview screen** to check it.
- Turn **Wireless debugging off** when you're done. Debugging, screen mirroring and Logcat slow the watch down and can stop it charging.

## Changing balls, colours or partners

Copy your Poké Ball PNG folder to `wear/assets-src/balls/`, edit `balls.yaml`, then:

```bash
cd wear
pip install pillow pyyaml
python3 tools/build_face.py
```

This rewrites the face's `res/` and the companion's ball images and colours, so the two always match. Raise `versionCode` in `face/build.gradle.kts` before installing, and commit the generated files. CI builds from them and never needs your PNGs.

## Sounds

- **Public** (what you share, and what CI builds): original sounds in `sounds/src/public/res/raw/`. Regenerate them with `python3 tools/make_public_sfx.py`.
- **Personal** (only on your watch): your own clips, never committed.
  ```bash
  brew install ffmpeg
  python3 tools/prep_sfx.py --catch "catch.mp3" --wobble "waiting.mp3" --caught "pokemon-in.mp3"
  ./gradlew :wear:sounds:installPersonalDebug
  ```
  Without clips, the personal build uses the public sounds.

## Testing tips

Fake battery levels to check every ball without waiting for a real charge:

```bash
$ADB shell dumpsys battery set level 97     # Miraidon Ball
$ADB shell dumpsys battery set level 100    # Master Ball, "Caught!"
$ADB shell dumpsys battery unplug           # everyday face
$ADB shell dumpsys battery reset            # ALWAYS finish with this
```

If you forget `reset`, the watch stays stuck in the fake state. Restarting the watch clears it.

| Problem | Fix |
|---|---|
| `adb: no devices` | Wireless debugging switches off when the watch sleeps or restarts. Turn it on again and wait for the green dot in Device Manager. |
| `more than one device` | Use `-s "$ANDROID_SERIAL"`, set as above. |
| Face looks unchanged after an update | Pick another face, then PokéCharge again. Check the version in Logcat (`DWF:WatchFaceRenderer` prints it). |
| Battery drops while on the charger | Close Running Devices and Logcat, turn Wireless debugging off, and re-seat the watch on the charger. |

## Releases

The **Build** workflow builds the phone app, the watch face and the Companion (public sounds only). Pushing a `v*` tag attaches `PokeCharge-<tag>.apk`, `PokeCharge-WatchFace-<tag>.apk` and `PokeCharge-WatchSounds-<tag>.apk` to the GitHub release, all signed with the PokéCharge release key.

To install a release on a watch:
```bash
adb install PokeCharge-WatchFace-<tag>.apk
adb install PokeCharge-WatchSounds-<tag>.apk
```
Then run the three permission commands above.

---
PokéCharge is an unofficial fan project, not affiliated with Nintendo, The Pokémon Company or Game Freak. Pokémon © Nintendo/Creatures Inc./GAME FREAK inc.
