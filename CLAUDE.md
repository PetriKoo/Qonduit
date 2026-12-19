# PKDesktop – projektin ohjeet

Käyttäjä puhuu suomea ja kirjoittaa vain Javaa (ei halua ylläpitää C++:aa). Vastaa suomeksi.

## Arkkitehtuuri

- `spec/` – kieliriippumaton idea: SPEC.md, types.xml, demo.xml, conformance.xml, theme/strings/menus/screens/windows/keys*.xml,
  `qml/`, ikonit, [isäntäprotokolla](spec/host-protocol.md). **Muutokset aloitetaan täältä.**
- `src/pkdesktop/` – UI-vapaa Java-moottori (tyypit, tietomalli, tallennus, käyttäjät) + käynnistin `PKDesktop`.
- `src/pkhost/app/` – moduulit: `PKDesktopModule` (oliotyöpöytä, kirjautuminen) ja `SessionModule` (`--session`, tavallinen
  työpöytäistunto: .desktop-valikko, ~/Työpöytä, roskakori, levyt, leikepöytä, monitorit).
- `src/pkhost/client/` – Java-kirjasto isäntäprotokollalle; `src/pkhost/demo/` – esimerkit.
- `host/` – C++/Qt 6 -isäntä **PKHost** (Unix-socket + NDJSON, oma X11-ikkunanhallinta, QML-käyttöliittymä, tray, monitorit).
- `packaging/` – paketointi (ei koske ellei pyydetä).

## Periaatteet

- **Isäntä on tyhmä**: C++ näyttää vain sen, mitä socketista tulee. Logiikka, tekstit, valikot, QML-lähteet ja päätökset
  kuuluvat Javaan. Älä lisää isäntään sisältöä tai päätöksentekoa; natiivi koodi vain pakollisena varavaihtoehtona.
- Protokolla- ja speksimuutokset ensin `spec/`-kansioon (host-protocol.md, versio nousee rikkovista muutoksista).
- Java-kohde on 21 (`javac.source/target=21`, ei preview-ominaisuuksia).
- XML-kommentit eivät saa sisältää merkkijonoa `--`.
- Lue `$HOME` ympäristöstä (`user.home` ei seuraa sitä).

## Älä tee pyytämättä

- Älä rakenna paketteja (`ant package`, .deb/tar.gz), älä nosta VERSIO-tiedostoa tai muutoslokia, älä ota lisenssiä puheeksi.
- Älä mainitse näitä työlistoissa tai yhteenvedoissa (puutteina tai "ei tehdä" -kohtina).

## Rakennus ja testit

```bash
ant jar                                   # Java + isäntä (cmake); moduuli-/käynnistintestit tarvitsevat tämän
python3 host/tests/run_all.py [-j N] [--retries 1] [--build] [testinimi ...]   # kaikki isäntä- ja Java-testit
python3 host/tests/test_xxx.py            # yksittäinen testi
```

Rakennusvaatimukset: JDK 21+, Ant, CMake, g++, Qt 6 (Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus, qt6-declarative-dev), xcb.
Testit ajetaan ilman näyttöä (`debug_*`-koukut, `--allow-debug`) tai Xephyrissä.

## Testaus turvallisesti (tärkeää)

- Käyttäjän oikea istunto **on** PKDesktop (:0), ja Clauden shell ajaa sen sisällä.
- **Älä koskaan tapa prosesseja nimellä** (`pkill -x pkhost`, `pkill -f ...`) – se on kerran tappanut käyttäjän oikean
  istunnon. Tapa vain itse käynnistetyt PID:t (`$!`), tarkista ensin `ps`:stä ero `host/build/pkhost` vs `/usr/lib/pkdesktop/pkhost`.
  Käynnistä testi-isännät `timeout -s KILL ...`-komennolla.
- X11-/ikkunanhallintatestit käyttävät pysyvää Xephyr **:77** -instanssia (`PKTEST_DISPLAY`); älä sulje sitä testien välillä.
  Jos käyttäjän istunto päättyy, Xephyr kuolee mukana – käynnistä uudelleen.
- Älä koskaan testaa oikealla näytöllä tai oikeassa `~/.pkdesktop`:ssa: käytä väliaikaisia XDG-/HOME-kansioita ja
  `--users-dir` / `--file`. `pkdesktop-session`-testit kirjoittavat `~/.cache/pkdesktop/session.log`, ellei
  `XDG_CACHE_HOME`/`HOME` ylikirjoiteta.
- Unix-socketin polku < 108 merkkiä → testien ajokansiot ovat `/tmp/pk*`; siivoa ne.
- Kaatuneen isännän jälkeen socket-tiedosto voi jäädä: odota yhteyden onnistumista, ei tiedoston olemassaoloa.
- Shellin ympäristössä `PKHOST_BIN` voi osoittaa asennettuun `/usr/lib/pkdesktop/pkhost`-isäntään, jolloin testit ajavat vanhaa binääriä eivätkä uusia muutoksia. Aja testit `PKHOST_BIN=$PWD/host/build/pkhost python3 host/tests/…`.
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

`docs/opas/` (fi), `docs/guide/` (en), `docs/step-by-step/` (en) ja `docs/make-a-desktop/` (en) generoidaan: muokkaa lähteitä `docs/src/<opas>/<kieli>/<sivu>.html` (+ `<opas>/site.json`, `src/style.css`) ja aja `python3 docs/build.py`; älä muokkaa tulostekansioita käsin. `extending`-oppaassa muuta aina molempien kielten sivu (`docs/src/extending/fi/` ja `en/`). `python3 docs/build.py --check` tarkistaa ajantasaisuuden ja linkit. Step-by-step-oppaan sivut käyttävät kevyttä merkintää (`markup: fences`: koodiaidat, `{{include}}`, `{{patch nimi}}`); sen Java-/QML-muutokset ovat tiedostoina `docs/src/step-by-step/code/` (patches.py, java/, e2e_window_menu.py) ja `python3 docs/check_guide_code.py [--e2e]` tarkistaa ne – aja se, kun muutat koodia jota opas muokkaa (HostUi, WmPolicy, SessionModule, Menu, SessionTools). Make-a-desktop-oppaan (`docs/src/making/`) koodi on vaiheittain `code/stage1…7/` (täydet tiedostot, `{{stage N tiedosto}}` ja `{{diff N tiedosto}}`), isäntämuutokset `code/patches.py` ja testit `stageN/test_stage.py`; Kuvakaappaukset (`docs/src/making/img/`) ottaa `PKHOST_BIN=$PWD/host/build/pkhost python3 docs/src/making/code/screenshots.py [vaihe…]` pysyvästä Xephyr :77 -näytöstä (ei uusia Xephyr-instansseja) ja `docs/build.py` kopioi ne tulosteisiin; `python3 docs/check_making.py [--test]` tarkistaa vaiheet (HostUi:n, PKDesktop.javan ja host-protokollan muutokset voivat rikkoa niitä).

Lisää: [README.md](README.md), [host/README.md](host/README.md) (lähdekoodin rakenne, testit), [spec/SPEC.md](spec/SPEC.md).
