# Qonduit

Qonduit on "tyhmä" Qt-isäntä ja väylä sen ohjaamiseen. C++/Qt 6 -ohjelma `qonduit-host` piirtää kokoruudun, ikkunat,
tehtäväpalkin, valikot ja QML-näkymät ja toimii X11-ikkunanhallintana. Kaikki logiikka, tekstit ja päätökset tulevat
moduuleilta, jotka puhuvat isännälle Unix-socketin kautta (rivi JSONia per viesti, [`protocol.md`](protocol.md)).

**Moduulin voi kirjoittaa millä tahansa kielellä**, joka osaa Unix-socketin ja JSONin. Java-asiakas (`qonduit.client`) on
yksi esimerkki; isäntätestit ohjaavat isäntää Pythonilla ([`host/tests/testlib.py`](host/tests/testlib.py)).

```
 moduuli (Java)    ──┐                     ┌── kokoruutu, ikkunat, tehtäväpalkki, valikot
 moduuli (Python)  ──┼── Unix-socket ──────┤   (qonduit-host, C++ / Qt 6)
 moduuli (muu)     ──┘   JSON-rivit        └── X11-ikkunanhallinta, QML-näkymät, ilmoitusalue
```

| Polku | Sisältö |
|---|---|
| [`protocol.md`](protocol.md) | *Qonduit protocol*: viestit, komponentit, oliotyöpöytä, teema, valikot, ikkunanhallinta, QML |
| [`host/`](host/README.md) | C++/Qt-isäntä `qonduit-host` ja sen testit (`host/tests/`) |
| `java/src/qonduit/client/` | Java-asiakas (`HostClient`, `HostWindow`, `Ui`, `Menu`, `DesktopApi`, `HostWm`, …) |
| `java/src/qonduit/demo/` | Pienet Java-esimerkit (`HelloWorld`, `InventoryDemo`, `QmlDemo`, `TilingDemo`, `IconDemo`) |
| [`examples/pkdesktop/`](examples/pkdesktop/README.md) | **PKDesktop**: kokonainen työpöytä Qonduitin päällä (Java), esimerkki siitä, mitä Qonduitilla voi tehdä |
| `VERSION` | Qonduitin versio |

## Rakennus

```bash
ant              # Java-asiakas (java/dist/qonduit.jar) ja isäntä (host/build/qonduit-host)
ant jar          # vain Java-asiakas
ant host         # vain isäntä
ant examples     # lisäksi PKDesktop-esimerkki (examples/pkdesktop/dist/PKDesktop.jar)
```

Vaatimukset: JDK 21+, Ant, CMake, g++, Qt 6 (Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus), xcb.

## Testit

```bash
python3 host/tests/run_all.py -j 4 --retries 1   # Qonduitin testit yhteenvedolla (X11-testit sarjassa, Xephyr :77)
python3 host/tests/test_protocol.py              # yksittäinen testi
```

Testit käyttävät isännän resurssikansiona PKDesktop-esimerkin `spec/`-kansiota (`QONDUIT_TEST_SPEC` vaihtaa sen).
PKDesktopin omat testit: [`examples/pkdesktop/README.md`](examples/pkdesktop/README.md). Työohjeet ja turvallisen
testauksen säännöt: [`CLAUDE.md`](CLAUDE.md).

## Ajonaikaiset nimet

| Asia | Arvo |
|---|---|
| Ohjelma | `qonduit-host` |
| Socket | `$XDG_RUNTIME_DIR/qonduit/qonduit.sock`, ympäristömuuttuja `QONDUIT_SOCKET` |
| Välimuisti | `$XDG_RUNTIME_DIR/qonduit/cache` |
| Käynnistysvalikon moduulit | `~/.config/qonduit/modules/*.json` |
| Ympäristömuuttujat | `QONDUIT_BIN` (isännän polku käynnistimille ja testeille), `QONDUIT_SPEC` (resurssikansio), `QONDUIT_TRAY`, `QONDUIT_QML_GL`, `QONDUIT_ICON_THEME`, `QONDUIT_WM_TRACE`, `QONDUIT_WM_TRACE_FILE` |

Isäntä lukee logon, oletus-QML:t ja ikonit resurssikansiosta (`--spec-dir`, `QONDUIT_SPEC` tai lähin `spec/`-kansio
ohjelman yläpuolella). PKDesktopin käynnistin antaa sille PKDesktopin `spec/`-kansion.
