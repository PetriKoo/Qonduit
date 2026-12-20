# Studio – työtiloihin perustuva työpöytä Qonduitilla

*In English: [README.md](README.md)*

Studio on toinen esimerkki siitä, mitä Qonduitilla voi tehdä: PKDesktopista täysin poikkeava, tyylikäs työpöytä, joka on kirjoitettu
Javalla ja jonka ulkoasu on kokonaan moduulin QML:ää. Se on PKDesktopin *Make your own desktop* -oppaan
(`examples/pkdesktop/docs/make-a-desktop/`) valmis lopputulos omana projektinaan.

![Studio](../pkdesktop/docs/src/making/img/stage6-home.png)

- **Työtilat** (*Work*, *Home*, *Play*…): jokaisella oma väri, joka värittää koko työpöydän; lisää, nimeä ja poista palkista.
- **Palkki** (`bar.qml`): Studio-painike, työtilat ikkunamäärineen, ikkunapainikkeet, kello.
- **Haku** (`palette.qml`, Super+Välilyönti tai Studio-painike): ikkunat, asennetut ohjelmat ja komennot samasta kentästä.
- **Kortit**: työtilakohtaiset muistiinpanot ja ohjelmat työpöydällä.
- **Ikkunakehykset** (`frame.qml`) ja teema, joka seuraa työtilaa.
- **Istunto**: ympäristö, apuohjelmat (ilmoitukset, polkit, leikepöytä) ja automaattisesti käynnistyvät ohjelmat.

## Rakennus ja ajo

```bash
cd examples/studio
ant                                   # Qonduit (qonduit.jar + isäntä) ja dist/Studio.jar
python3 tests/test_studio.py          # testi Xephyr-näytössä :77
```

Kokeilu omassa sisäkkäisessä näytössä (Studio on ikkunanhallinta, joten älä aja sitä työpöydällä, jolla on jo oma):

```bash
Xephyr :78 -screen 1280x800 &
DISPLAY=:78 java -jar dist/Studio.jar --no-autostart
```

`java -jar dist/Studio.jar` käynnistää isännän (`qonduit-host`: `QONDUIT_BIN`, `../../host/build/qonduit-host` tai `PATH`)
resurssikansiolla `spec/` ja sitten moduulin. Isännän valinnat: `--windowed`, `--no-splash`, `--no-wm`, `--allow-debug`, `--spec-dir`;
moduulin: `--no-autostart` (tai `STUDIO_AUTOSTART=0`). Pelkkä moduuli valmiiksi käynnissä olevaa isäntää vasten:
`java -cp dist/Studio.jar qonduit.studio.Studio`.

Kirjautumisvalikkoon: kopioi `session/studio-session` polkuun `/usr/local/bin/` (aseta siinä `STUDIO_DIR`) ja
`session/studio.desktop` kansioon `/usr/share/xsessions/`.

## Rakenne

| Tiedosto | Tehtävä |
|---|---|
| `Launcher.java` | käynnistää isännän ja moduulin, sammuttaa isännän lopuksi |
| `Studio.java` | moduulin osien kytkentä |
| `Activities.java`, `Settings.java` | työtilat (X11-työtilat) ja asetuskansio (`$XDG_CONFIG_HOME/studio`) |
| `Bar.java`, `bar.qml` | palkki: data Javasta, tapahtumat QML:stä (`HostClient.on("shell_qml_event", …)`) |
| `Palette.java`, `palette.qml`, `Apps.java` | haku ja asennetut ohjelmat (.desktop-tiedostot) |
| `Cards.java` | työpöydän kortit |
| `Look.java`, `Skin.java`, `frame.qml` | värit, teema, tekstit ja ikkunakehykset |
| `Shortcuts.java` | pikanäppäimet |
| `Session.java` | istunnon ympäristö, apuohjelmat ja automaattinen käynnistys |
| `dialog.qml` | kysymykset ja viestiruudut Studion tyylillä (Skin lähettää; ilman sitä isäntä näyttää Qt:n omat ikkunat) |
| `spec/` | isännän resurssit: logo ja oletuskehys (`qml/windowframe.qml`, kunnes Studio on lähettänyt omansa) |

Oppaan vaihekoodi (`examples/pkdesktop/docs/src/making/code/stage1…7/`) on erillinen kopio, joka selittää rakentamisen vaihe vaiheelta;
tämä projekti on se, jota ajetaan ja kehitetään eteenpäin.
