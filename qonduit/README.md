# Qonduit

Qonduit on "tyhmä" Qt-isäntä ja väylä sen ohjaamiseen: C++/Qt 6 -ohjelma `qonduit-host` piirtää kokoruudun, ikkunat,
tehtäväpalkin, valikot, QML-näkymät ja toimii X11-ikkunanhallintana. Kaikki logiikka, tekstit ja päätökset tulevat
moduuleilta, jotka puhuvat isännälle Unix-socketin kautta (rivi JSONia per viesti). Moduulin voi kirjoittaa millä
tahansa kielellä; Java-asiakas on valmiina.

PKDesktop on oma projektinsa, joka käyttää Qonduitia. Qonduit ei riipu PKDesktopista.

| Polku | Sisältö |
|---|---|
| [`protocol.md`](protocol.md) | *Qonduit protocol*: viestit, komponentit, oliotyöpöytä, teema, valikot, ikkunanhallinta, QML |
| [`host/`](host/README.md) | C++/Qt-isäntä `qonduit-host` ja sen testit (`host/tests/`) |
| `java/src/qonduit/client/` | Java-asiakas (`HostClient`, `HostWindow`, `Ui`, `Menu`, `DesktopApi`, `HostWm`, …) |
| `java/src/qonduit/demo/` | Esimerkkimoduulit (`HelloWorld`, `InventoryDemo`, `QmlDemo`, `TilingDemo`, `IconDemo`) |
| `VERSION` | Qonduitin versio |

## Rakennus

```bash
ant -f qonduit/build.xml        # Java-asiakas (java/dist/qonduit.jar) ja isäntä (host/build/qonduit-host)
ant -f qonduit/build.xml jar    # vain Java-asiakas
ant -f qonduit/build.xml host   # vain isäntä
```

Vaatimukset: JDK 21+, Ant, CMake, g++, Qt 6 (Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus), xcb.
PKDesktopin `ant jar` rakentaa Qonduitin ensin.

## Ajonaikaiset nimet

| Asia | Arvo |
|---|---|
| Ohjelma | `qonduit-host` |
| Socket | `$XDG_RUNTIME_DIR/qonduit/qonduit.sock`, ympäristömuuttuja `QONDUIT_SOCKET` |
| Välimuisti | `$XDG_RUNTIME_DIR/qonduit/cache` |
| Käynnistysvalikon moduulit | `~/.config/qonduit/modules/*.json` |
| Ympäristömuuttujat | `QONDUIT_BIN` (isännän polku käynnistimille ja testeille), `QONDUIT_SPEC` (resurssikansio), `QONDUIT_TRAY`, `QONDUIT_QML_GL`, `QONDUIT_ICON_THEME`, `QONDUIT_WM_TRACE`, `QONDUIT_WM_TRACE_FILE` |

Isäntä lukee logon, oletus-QML:t ja ikonit resurssikansiosta (`--spec-dir`, `QONDUIT_SPEC` tai lähin `spec/`-kansio
ohjelman yläpuolella). PKDesktopissa se on PKDesktopin `spec/`.
