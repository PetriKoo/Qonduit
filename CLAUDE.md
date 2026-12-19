# Qonduit – projektin ohjeet

Käyttäjä puhuu suomea ja kirjoittaa vain Javaa (ei halua ylläpitää C++:aa). Vastaa suomeksi.

## Arkkitehtuuri

**Qonduit on pääprojekti (repon juuri). PKDesktop (`examples/pkdesktop/`) on esimerkki siitä, mitä Qonduitilla voi tehdä,
ja Java on esimerkkikieli: moduulin voi kirjoittaa millä tahansa kielellä.** Qonduit ei saa riippua PKDesktopista.

Qonduit (juuri):
- `host/` – C++/Qt 6 -isäntä `qonduit-host` (Unix-socket + NDJSON, oma X11-ikkunanhallinta, QML-käyttöliittymä, tray,
  monitorit); testit `host/tests/` (Python, `testlib.py`, `run_all.py`).
- `protocol.md` – *Qonduit protocol*. `java/src/qonduit/client/` – Java-asiakas; `java/src/qonduit/demo/` – pienet esimerkit.
- `python/qonduit/` – Python-asiakas (vain standardikirjasto), `python/examples/` – esimerkit; testi `host/tests/test_python_client.py`.
- `build.xml` (`ant` = qonduit.jar + isäntä, `ant examples` = myös PKDesktop), `VERSION`, [README](README.md).

PKDesktop (`examples/pkdesktop/`, NetBeans-projekti; komennot ajetaan siinä kansiossa):
- `spec/` – kieliriippumaton idea: SPEC.md, types.xml, demo.xml, conformance.xml, theme/strings/menus/screens/windows/keys*.xml,
  `qml/`, ikonit. **PKDesktopin muutokset aloitetaan täältä.** Qonduitin testit käyttävät tätä isännän resurssikansiona
  (`testlib.SPEC`, `QONDUIT_TEST_SPEC`).
- `src/pkdesktop/` – UI-vapaa Java-moottori (tyypit, tietomalli, tallennus, käyttäjät) + käynnistin `PKDesktop` (etsii
  isännän `../../host/build/qonduit-host` ja antaa sille `--spec-dir spec`).
- `src/pkdesktop/app/` – moduulit: `PKDesktopModule` (oliotyöpöytä, kirjautuminen) ja `SessionModule` (`--session`, tavallinen
  työpöytäistunto: .desktop-valikko, ~/Työpöytä, roskakori, levyt, leikepöytä, monitorit). `src/pkdesktop/demo/` – `ObjectDesktopDemo`.
- `tests/` – PKDesktopin Python-testit Qonduitin päällä ja `tests/run_all.py` (myös Qonduitin testit ja Java-testit).
- `docs/` – oppaat (ks. alla). `packaging/` – paketointi (ei koske ellei pyydetä).

Studio (`examples/studio/`, Ant-projekti; komennot ajetaan siinä kansiossa): oppaan *Make your own desktop* valmis työpöytä
omana esimerkkinään. `src/qonduit/studio/` (moduuli + `Launcher`, joka käynnistää isännän), `spec/` (isännän resurssit: logo ja oletuskehys; kysymykset ovat `dialog.qml`:ssä),
`session/` (istuntoskripti ja .desktop), `tests/test_studio.py` (Xephyr :77). `ant` = Qonduit + `dist/Studio.jar`. Oppaan vaihekoodi
(`examples/pkdesktop/docs/src/making/code/`) on erillinen: muutos toiseen ei siirry toiseen itsestään.

## Periaatteet

- **Isäntä on tyhmä**: C++ näyttää vain sen, mitä socketista tulee. Logiikka, tekstit, valikot, QML-lähteet ja päätökset
  kuuluvat Javaan. Älä lisää isäntään sisältöä tai päätöksentekoa; natiivi koodi vain pakollisena varavaihtoehtona.
- Protokollamuutokset ensin `protocol.md`:hen (versio nousee rikkovista muutoksista), PKDesktopin speksimuutokset `examples/pkdesktop/spec/`-kansioon.
- Java-kohde on 21 (`javac.source/target=21`, ei preview-ominaisuuksia).
- XML-kommentit eivät saa sisältää merkkijonoa `--`.
- Lue `$HOME` ympäristöstä (`user.home` ei seuraa sitä).

## Älä tee pyytämättä

- Älä rakenna paketteja (`ant package`, .deb/tar.gz), älä nosta VERSIO-tiedostoa tai muutoslokia, älä ota lisenssiä puheeksi.
- Älä mainitse näitä työlistoissa tai yhteenvedoissa (puutteina tai "ei tehdä" -kohtina).

## Rakennus ja testit

```bash
ant                                       # juuressa: qonduit.jar + isäntä
ant examples                              # juuressa: lisäksi PKDesktop (jar ja testiluokat)
python3 host/tests/run_all.py [-j N] [--retries 1] [testinimi ...]   # Qonduitin testit (ei saa riippua PKDesktopin Java-koodista)
python3 host/tests/test_xxx.py            # yksittäinen Qonduit-testi

cd examples/pkdesktop
ant jar compile-test                      # Qonduit + PKDesktop + Java-testiluokat; moduuli-/käynnistintestit tarvitsevat tämän
python3 tests/run_all.py [-j N] [--retries 1] [--build] [--no-java] [testinimi ...]   # kaikki: Qonduit + PKDesktop + Java
python3 tests/test_xxx.py                 # yksittäinen PKDesktop-testi (käyttää ../../host/tests/testlib.py:tä)
```

Jos ant valittaa `platforms.JDK_23.home`-ominaisuudesta: `ant -Dplatforms.JDK_23.home=/usr/lib/jvm/java-25-openjdk-amd64 jar`.

Rakennusvaatimukset: JDK 21+, Ant, CMake, g++, Qt 6 (Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus, qt6-declarative-dev), xcb.
Testit ajetaan ilman näyttöä (`debug_*`-koukut, `--allow-debug`) tai Xephyrissä.

## Testaus turvallisesti (tärkeää)

- Käyttäjän oikea istunto **on** PKDesktop (:0), ja Clauden shell ajaa sen sisällä.
- **Älä koskaan tapa prosesseja nimellä** (`pkill -x qonduit-host`, `pkill -x pkhost`, `pkill -f ...`) – se on kerran tappanut käyttäjän oikean
  istunnon. Tapa vain itse käynnistetyt PID:t (`$!`), tarkista ensin `ps`:stä ero `host/build/qonduit-host` vs asennettu `/usr/lib/pkdesktop/pkhost` (vanha nimi) tai `/usr/lib/pkdesktop/qonduit-host`.
  Käynnistä testi-isännät `timeout -s KILL ...`-komennolla. Jos tapat PKDesktop-käynnistimen (Java) SIGKILLillä, sen
  käynnistämä isäntä jää henkiin: tapa myös se PID:llä.
- X11-/ikkunanhallintatestit käyttävät pysyvää Xephyr **:77** -instanssia (`PKTEST_DISPLAY`); älä sulje sitä testien välillä.
  Jos käyttäjän istunto päättyy, Xephyr kuolee mukana – käynnistä uudelleen.
- Älä koskaan testaa oikealla näytöllä tai oikeassa `~/.pkdesktop`:ssa: käytä väliaikaisia XDG-/HOME-kansioita ja
  `--users-dir` / `--file`. `pkdesktop-session`-testit kirjoittavat `~/.cache/pkdesktop/session.log`, ellei
  `XDG_CACHE_HOME`/`HOME` ylikirjoiteta.
- Unix-socketin polku < 108 merkkiä → testien ajokansiot ovat `/tmp/pk*`; siivoa ne.
- Kaatuneen isännän jälkeen socket-tiedosto voi jäädä: odota yhteyden onnistumista, ei tiedoston olemassaoloa.
- Shellin ympäristössä `QONDUIT_BIN` voi osoittaa asennettuun isäntään, jolloin testit ajavat vanhaa binääriä eivätkä uusia muutoksia. Aja testit juuressa `QONDUIT_BIN=$PWD/host/build/qonduit-host python3 host/tests/…`. (Vanhaa `PKHOST_BIN`-muuttujaa ei enää lueta.)
- Kaatumisten jälkitutkinta: `~/.cache/pkdesktop/session.log` ja `~/.xsession-errors.old`.

## C++-sudenkuopat

- Jaettu muuttuva tila (esim. `g_ext`) nimettyyn nimiavaruuteen + `inline`-muuttujana *Internal.h-otsikkoon, ei anonyymiin
  nimiavaruuteen (jokainen käännösyksikkö saisi oman kopion).
- `Qt::Popup`-QML-näkymät eivät saa avainfokusta, kun isäntä on WM → `PopupGuard` sulkee ulkoklikkauksella ja syöttää näppäimet
  (`host.keyPressed`); popup-QML:t käyttävät `handleKey`.
- QML-latausvirhe putoaa hiljaa varavaihtoehtoon – tarkista stderr.
- QML-näkymän `objectName`:t Repeater-delegaateissa pitää olla yksilölliset (`findObject`).
- ASAN-ajo: `cmake -DCMAKE_CXX_FLAGS=-fsanitize=address` omaan /tmp-kansioon.

## Oppaat

Oppaat ovat PKDesktop-esimerkin kansiossa; alla polut ovat suhteessa `examples/pkdesktop/`-kansioon. `docs/opas/` (fi), `docs/guide/` (en), `docs/step-by-step/` (en) ja `docs/make-a-desktop/` (en) generoidaan: muokkaa lähteitä `docs/src/<opas>/<kieli>/<sivu>.html` (+ `<opas>/site.json`, `src/style.css`) ja aja `python3 docs/build.py`; älä muokkaa tulostekansioita käsin. `extending`-oppaassa muuta aina molempien kielten sivu (`docs/src/extending/fi/` ja `en/`). `python3 docs/build.py --check` tarkistaa ajantasaisuuden ja linkit. Step-by-step-oppaan sivut käyttävät kevyttä merkintää (`markup: fences`: koodiaidat, `{{include}}`, `{{patch nimi}}`); sen Java-/QML-muutokset ovat tiedostoina `docs/src/step-by-step/code/` (patches.py, java/, e2e_window_menu.py) ja `python3 docs/check_guide_code.py [--e2e]` tarkistaa ne – aja se, kun muutat koodia jota opas muokkaa (HostUi, WmPolicy, SessionModule, Menu, SessionTools). Make-a-desktop-oppaan (`docs/src/making/`) koodi on vaiheittain `code/stage1…7/` (täydet tiedostot, `{{stage N tiedosto}}` ja `{{diff N tiedosto}}`), isäntämuutokset `code/patches.py` ja testit `stageN/test_stage.py`; Kuvakaappaukset (`docs/src/making/img/`) ottaa `QONDUIT_BIN=$PWD/../../host/build/qonduit-host python3 docs/src/making/code/screenshots.py [vaihe…]` pysyvästä Xephyr :77 -näytöstä (ei uusia Xephyr-instansseja) ja `docs/build.py` kopioi ne tulosteisiin; `python3 docs/check_making.py [--test]` tarkistaa vaiheet (HostUi:n, PKDesktop.javan ja Qonduit-protokollan muutokset voivat rikkoa niitä).

Lisää: [README.md](README.md), [host/README.md](host/README.md) (lähdekoodin rakenne, testit), [examples/pkdesktop/README.md](examples/pkdesktop/README.md), [examples/pkdesktop/spec/SPEC.md](examples/pkdesktop/spec/SPEC.md).
