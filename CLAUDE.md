# PKDesktop – projektin ohjeet

Käyttäjä puhuu suomea ja kirjoittaa vain Javaa (ei halua ylläpitää C++:aa). Vastaa suomeksi.

## Arkkitehtuuri

**Qonduit on pääprojekti; PKDesktop on esimerkki siitä, mitä Qonduitilla voi tehdä.** Qonduit ei saa riippua PKDesktopista.

- `spec/` – kieliriippumaton idea: SPEC.md, types.xml, demo.xml, conformance.xml, theme/strings/menus/screens/windows/keys*.xml,
  `qml/`, ikonit, [isäntäprotokolla](qonduit/protocol.md). **Muutokset aloitetaan täältä.**
- `src/pkdesktop/` – UI-vapaa Java-moottori (tyypit, tietomalli, tallennus, käyttäjät) + käynnistin `PKDesktop`.
- `src/pkdesktop/app/` – moduulit: `PKDesktopModule` (oliotyöpöytä, kirjautuminen) ja `SessionModule` (`--session`, tavallinen
  työpöytäistunto: .desktop-valikko, ~/Työpöytä, roskakori, levyt, leikepöytä, monitorit).
- `src/pkdesktop/demo/` – PKDesktopin moottoria käyttävä esimerkki (`ObjectDesktopDemo`).
- `tests/` – PKDesktopin Python-testit Qonduitin päällä (moduuli, istunto, käynnistin) ja `tests/run_all.py` (kaikki testit).
- `qonduit/` – **Qonduit**, oma projektinsa, jota PKDesktop käyttää (ei riipu PKDesktopista): [README](qonduit/README.md),
  `qonduit/host/` C++/Qt 6 -isäntä `qonduit-host` (Unix-socket + NDJSON, oma X11-ikkunanhallinta, QML-käyttöliittymä, tray,
  monitorit) ja testit, `qonduit/protocol.md` (*Qonduit protocol*), `qonduit/java/src/qonduit/client/` Java-asiakas,
  `qonduit/java/src/qonduit/demo/` esimerkit, `qonduit/build.xml` (qonduit.jar + isäntä), `qonduit/VERSION`.
  Myöhemmin erotetaan omaksi repokseen (`git subtree split --prefix=qonduit`).
- `packaging/` – paketointi (ei koske ellei pyydetä).

## Periaatteet

- **Isäntä on tyhmä**: C++ näyttää vain sen, mitä socketista tulee. Logiikka, tekstit, valikot, QML-lähteet ja päätökset
  kuuluvat Javaan. Älä lisää isäntään sisältöä tai päätöksentekoa; natiivi koodi vain pakollisena varavaihtoehtona.
- Protokollamuutokset ensin `qonduit/protocol.md`:hen (versio nousee rikkovista muutoksista), speksimuutokset `spec/`-kansioon.
- Java-kohde on 21 (`javac.source/target=21`, ei preview-ominaisuuksia).
- XML-kommentit eivät saa sisältää merkkijonoa `--`.
- Lue `$HOME` ympäristöstä (`user.home` ei seuraa sitä).

## Älä tee pyytämättä

- Älä rakenna paketteja (`ant package`, .deb/tar.gz), älä nosta VERSIO-tiedostoa tai muutoslokia, älä ota lisenssiä puheeksi.
- Älä mainitse näitä työlistoissa tai yhteenvedoissa (puutteina tai "ei tehdä" -kohtina).

## Rakennus ja testit

```bash
ant jar                                   # Qonduit (qonduit.jar + isäntä) + PKDesktop; moduuli-/käynnistintestit tarvitsevat tämän
ant compile-test                          # Java-testiluokat (run_all.py:n Java-testit)
python3 tests/run_all.py [-j N] [--retries 1] [--build] [--no-java] [testinimi ...]   # kaikki: Qonduit + PKDesktop + Java
python3 qonduit/host/tests/run_all.py [-j N] ...   # vain Qonduitin testit (ei saa riippua PKDesktopin Java-koodista)
python3 qonduit/host/tests/test_xxx.py            # yksittäinen Qonduit-testi
python3 tests/test_xxx.py                         # yksittäinen PKDesktop-testi (käyttää qonduit/host/tests/testlib.py:tä)
```

Jos ant valittaa `platforms.JDK_23.home`-ominaisuudesta: `ant -Dplatforms.JDK_23.home=/usr/lib/jvm/java-25-openjdk-amd64 jar`.

Rakennusvaatimukset: JDK 21+, Ant, CMake, g++, Qt 6 (Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus, qt6-declarative-dev), xcb.
Testit ajetaan ilman näyttöä (`debug_*`-koukut, `--allow-debug`) tai Xephyrissä.

## Testaus turvallisesti (tärkeää)

- Käyttäjän oikea istunto **on** PKDesktop (:0), ja Clauden shell ajaa sen sisällä.
- **Älä koskaan tapa prosesseja nimellä** (`pkill -x qonduit-host`, `pkill -x pkhost`, `pkill -f ...`) – se on kerran tappanut käyttäjän oikean
  istunnon. Tapa vain itse käynnistetyt PID:t (`$!`), tarkista ensin `ps`:stä ero `qonduit/host/build/qonduit-host` vs asennettu `/usr/lib/pkdesktop/pkhost` (vanha nimi) tai `/usr/lib/pkdesktop/qonduit-host`.
  Käynnistä testi-isännät `timeout -s KILL ...`-komennolla.
- X11-/ikkunanhallintatestit käyttävät pysyvää Xephyr **:77** -instanssia (`PKTEST_DISPLAY`); älä sulje sitä testien välillä.
  Jos käyttäjän istunto päättyy, Xephyr kuolee mukana – käynnistä uudelleen.
- Älä koskaan testaa oikealla näytöllä tai oikeassa `~/.pkdesktop`:ssa: käytä väliaikaisia XDG-/HOME-kansioita ja
  `--users-dir` / `--file`. `pkdesktop-session`-testit kirjoittavat `~/.cache/pkdesktop/session.log`, ellei
  `XDG_CACHE_HOME`/`HOME` ylikirjoiteta.
- Unix-socketin polku < 108 merkkiä → testien ajokansiot ovat `/tmp/pk*`; siivoa ne.
- Kaatuneen isännän jälkeen socket-tiedosto voi jäädä: odota yhteyden onnistumista, ei tiedoston olemassaoloa.
- Shellin ympäristössä `QONDUIT_BIN` voi osoittaa asennettuun isäntään, jolloin testit ajavat vanhaa binääriä eivätkä uusia muutoksia. Aja testit `QONDUIT_BIN=$PWD/qonduit/host/build/qonduit-host python3 qonduit/host/tests/…`. (Vanhaa `PKHOST_BIN`-muuttujaa ei enää lueta.)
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

`docs/opas/` (fi), `docs/guide/` (en), `docs/step-by-step/` (en) ja `docs/make-a-desktop/` (en) generoidaan: muokkaa lähteitä `docs/src/<opas>/<kieli>/<sivu>.html` (+ `<opas>/site.json`, `src/style.css`) ja aja `python3 docs/build.py`; älä muokkaa tulostekansioita käsin. `extending`-oppaassa muuta aina molempien kielten sivu (`docs/src/extending/fi/` ja `en/`). `python3 docs/build.py --check` tarkistaa ajantasaisuuden ja linkit. Step-by-step-oppaan sivut käyttävät kevyttä merkintää (`markup: fences`: koodiaidat, `{{include}}`, `{{patch nimi}}`); sen Java-/QML-muutokset ovat tiedostoina `docs/src/step-by-step/code/` (patches.py, java/, e2e_window_menu.py) ja `python3 docs/check_guide_code.py [--e2e]` tarkistaa ne – aja se, kun muutat koodia jota opas muokkaa (HostUi, WmPolicy, SessionModule, Menu, SessionTools). Make-a-desktop-oppaan (`docs/src/making/`) koodi on vaiheittain `code/stage1…7/` (täydet tiedostot, `{{stage N tiedosto}}` ja `{{diff N tiedosto}}`), isäntämuutokset `code/patches.py` ja testit `stageN/test_stage.py`; Kuvakaappaukset (`docs/src/making/img/`) ottaa `QONDUIT_BIN=$PWD/qonduit/host/build/qonduit-host python3 docs/src/making/code/screenshots.py [vaihe…]` pysyvästä Xephyr :77 -näytöstä (ei uusia Xephyr-instansseja) ja `docs/build.py` kopioi ne tulosteisiin; `python3 docs/check_making.py [--test]` tarkistaa vaiheet (HostUi:n, PKDesktop.javan ja Qonduit-protokollan muutokset voivat rikkoa niitä).

Lisää: [README.md](README.md), [qonduit/README.md](qonduit/README.md), [qonduit/host/README.md](qonduit/host/README.md) (lähdekoodin rakenne, testit), [spec/SPEC.md](spec/SPEC.md).
