# Qonduit-isäntä – C++/Qt-työpöytäisäntä moduuleille

*In English: [README.md](README.md)*

Qonduit on "tyhmä" työpöytä: se piirtää kokoruudun, taustakuvan, tehtäväpalkin ja ikkunat Qt:lla, mutta ei
sisällä liiketoimintalogiikkaa. **Ohjelmat (moduulit) voi kirjoittaa millä tahansa kielellä**; esimerkit ovat Javaa, ja
ne puhuvat isännälle Unix-socketin kautta. Protokolla: [`protocol.md`](../protocol.md).

```
 Java-moduuli ──┐                     ┌── ikkunat, tehtäväpalkki, kello
 Java-moduuli ──┼── Unix-socket ──────┤   (C++ / Qt 6, qonduit-host)
 (muu kieli)  ──┘   JSON-rivit        └── suuret taulukot suoraan SQLitestä
```

Yhden moduulin kaatuminen sulkee vain sen ikkunat; työpöytä ja muut moduulit jatkavat.

## Pikakäynnistys: PKDesktop-esimerkki isännän päällä

```bash
cd examples/pkdesktop
ant jar                        # kerran (rakentaa ensin Qonduitin: isäntä ja qonduit.jar)
java -jar dist/PKDesktop.jar   # isäntä (kokoruutu) + PKDesktop-moduuli yhdellä komennolla
java -jar dist/PKDesktop.jar --windowed        # tavalliseen ikkunaan
./start.sh --windowed          # sama kuin yllä, lyhyempi
```

Käynnistin ([`PKDesktop`](../examples/pkdesktop/src/pkdesktop/PKDesktop.java)) käynnistää isännän ja ajaa moduulin samassa Java-prosessissa;
kun toinen päättyy, se sammuttaa toisen siististi. Isännän valinnat (`--windowed`, `--no-splash`, `--spec-dir`,
`--allow-debug`) menevät isännälle, muut moduulille (`--users-dir`, `--file`, `--session`).

Käynnistyksessä isäntä näyttää logon mustalla taustalla. **Kirjautumisruutu ja tervetuloruutu eivät ole isännän koodia**:
PKDesktop-moduuli näyttää ne isännän täysruudun näkyminä ([`LoginUi`](../examples/pkdesktop/src/pkdesktop/app/LoginUi.java), protokolla luku 8): **ulkoasu on QML:ää**
([`spec/qml/login.qml`](../examples/pkdesktop/spec/qml/login.qml) ja `welcome.qml`, luku 13), logiikka Javaa. Tekstit ja ajat ovat tiedostossa
[`spec/screens.xml`](../examples/pkdesktop/spec/screens.xml), värit ja mitat teemassa (`spec/theme.xml`), Käynnistä-valikko tiedostossa
`spec/menus.xml`. **Moduuli tarkistaa tunnukset**
([`UserStore`](../examples/pkdesktop/src/pkdesktop/UserStore.java): PBKDF2-tiivisteet, kirjainkoosta riippumattomat tunnukset) ja lataa
käyttäjän oman työpöydän `~/.pkdesktop/users/<tunnus>/desktop.xml`.

PKDesktop-moduuli ([`PKDesktopModule`](../examples/pkdesktop/src/pkdesktop/app/PKDesktopModule.java)) on **speksimoottori Java-moduulina** (ei omaa käyttöliittymää):
`spec/types.xml` (tyypit, kentät, hyväksyntä), yhteenvedot, pudotuskysymykset (`<on-drop>`), toiminnot ja tallennus
(`spec/demo.xml` ensimmäisellä kerralla). Isäntä piirtää ikonit ja ikkunat; moduuli päättää pudotuksista ja
tallentaa jokaisen muutoksen. Kehitystä ja testejä varten: `--file polku.xml` ohittaa
kirjautumisen ja käyttää yhtä tiedostoa, `--users-dir kansio` siirtää käyttäjätiedot muualle.
Aiemmin tallennettu `~/.pkdesktop/host/desktop.xml` siirtyy ainoalle käyttäjälle ensimmäisellä kirjautumisella. Uusi tyyppi lisätään edelleen vain `types.xml`:ään. Kenttälomake aukeaa ei-säiliön kaksoisklikkauksella
(muutokset tallentuvat heti; kenttien nimenmuutos puuttuu vielä).

## Rakennus ja käynnistys

Vaatii: Qt 6 (Widgets, Network, Sql + SQLite-ajuri, Qml/Quick/QuickWidgets: `qt6-declarative-dev`), libxcb (`libxcb1-dev`), CMake, Ninja ja g++.

```bash
cmake -S host -B host/build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build host/build
host/build/qonduit-host                # kokoruutu; sulku: Käynnistä → Sammuta (tai Alt+F4, tai SIGTERM/Ctrl-C)
host/build/qonduit-host --windowed     # tavalliseen ikkunaan (kehitys)
```

Valinnat: `--windowed`, `--no-splash` (ohita logoruutu), `--no-wm` (ei ikkunanhallintaa), `--spec-dir <kansio>`, `--allow-debug` (vain testit).

## Ikkunanhallinta (X11)

Qonduit toimii myös **X11-ikkunanhallitsijana** ([`WindowManager`](src/WindowManager.cpp)): kun mikään muu hallitsija ei ole käynnissä
(oma X-istunto, `pkdesktop-session`), muiden ohjelmien (xterm, Firefox...) ikkunat tulevat työpöydän ikkunoiksi: kehys ja otsikko,
raahaus, koonmuutos, pienennys, tehtäväpalkin painike, kohdistus klikkauksella ja sulkeminen (`WM_DELETE_WINDOW`, tarvittaessa
`kill`). Toisen hallitsijan ollessa käynnissä (esim. kehitys toisen työpöydän sisällä) Qonduit toimii kuten ennen eikä hallitse muita
ikkunoita. Wayland-istuntoa ei tueta. Isäntä hoitaa nopeat asiat (kehykset, raahaus, kohdistus); **säännöt ovat Javan päätettävissä**:
moduuli saa tapahtumat muiden ohjelmien ikkunoista (`host.wm().onWindowAdded(...)`), voi siirtää, suurentaa ja sulkea niitä
(`moveResize`, `setState`, `close`) ja määrätä säännöillä, miten uudet ikkunat sijoitetaan (`setRules`, `WmRule`: keskitys, koko,
suurennus, ei kehystä, ei tehtäväpalkkipainiketta). PKDesktop-moduuli lukee säännöt tiedostosta [`spec/windows.xml`](../examples/pkdesktop/spec/windows.xml);
[`TilingDemo`](../java/src/qonduit/demo/TilingDemo.java) on 60 rivin esimerkki ruudukkoon asettavasta ikkunanhallinnasta. Kehysten värit tulevat
teemasta (`frame_*`). **Pikanäppäimet, työtilat ja asettelut** ovat myös Javan määrättävissä: PKDesktop-moduuli lukee ne tiedostosta [`spec/keys.xml`](../examples/pkdesktop/spec/keys.xml)
([`WmPolicy`](../examples/pkdesktop/src/pkdesktop/app/WmPolicy.java)): Super+1–4 vaihtaa työtilaa, Super+Shift+1–4 siirtää ikkunan, Alt+Tab kiertää ikkunoita, Super+t vaihtaa
asettelua (vapaa → ruudukko → pääikkuna + pino), Super+q sulkee, Super+ylös suurentaa. Muokkaa tiedostoa tai kirjoita oma politiikka
(`host.wm().setKeys(...)`, `onKey`, `WmLayouts`). Protokolla: luku 12.

## Hello World

Pienin moduuli: ikkuna, jossa on teksti ja painike ([`HelloWorld.java`](../java/src/qonduit/demo/HelloWorld.java)):

```java
try (HostClient host = HostClient.connect( "HelloWorld" )) {          // 1. yhdistä isäntään
    AtomicInteger clicks = new AtomicInteger();
    HostWindow window = host.window( "main", "Hei maailma" ).size( 320, 160 )   // 2. kuvaa ikkuna
            .add( Ui.label( "greeting", "Hei maailma!" ) )
            .add( Ui.button( "hello", "Paina minua" ) );
    window.onClick( "hello", e ->                                      // 3. reagoi käyttäjään
            window.setText( "greeting", "Painettu " + clicks.incrementAndGet() + " kertaa" ) );
    window.onClose( host::stop );                                      // ikkunan sulkeminen päättää moduulin
    window.show();                                                     // 4. näytä ikkuna
    host.run();                                                        // 5. käsittele tapahtumat
}
```

Ajo: käynnistä isäntä (`host/build/qonduit-host --windowed`, tai asennettuna
`QONDUIT_SPEC=/usr/share/pkdesktop/spec /usr/lib/pkdesktop/qonduit-host --windowed`) ja sitten
`java -cp java/dist/qonduit.jar qonduit.demo.HelloWorld`. Moduuli ei piirrä mitään itse: se kertoo isännälle ikkunan
sisällön ja saa takaisin käyttäjän toiminnot. Johdossa kulkee rivi JSONia per viesti (protokolla: `protocol.md`).

## Java-moduulin kirjoittaminen

Java-kirjasto on pakettina `qonduit.client` (`java/src/qonduit/client/`, `java/dist/qonduit.jar`; mukana myös PKDesktopin jarissa):

```java
try (HostClient host = HostClient.connect("Varasto")) {
    HostWindow w = host.window("main", "Varasto").size(600, 400)
        .add(Ui.textInput("query").placeholder("Hae..."))
        .add(Ui.button("search", "Hae"))
        .add(Ui.table("results").stretch(1).inline(List.of("Koodi", "Nimi"), rows));

    w.onClick("search", e -> {                       // e.text("query") = kentän arvo
        w.setTable("results", columns, haeRivit(e.text("query")));
    });
    w.onRowActivated("results", e -> System.out.println(e.row()));
    w.onClose(() -> { try { host.close(); } catch (IOException ignored) {} });
    w.show();
    host.run();                                      // käsittelee tapahtumat, kunnes yhteys päättyy
}
```

Toimiva esimerkki: [`java/src/qonduit/demo/InventoryDemo.java`](../java/src/qonduit/demo/InventoryDemo.java).
Ajo käynnissä olevaa isäntää vasten: `java -cp java/dist/qonduit.jar qonduit.demo.InventoryDemo`.

Sama Pythonilla: [`python/README.md`](../python/README.md) ja [`python/examples/inventory.py`](../python/examples/inventory.py).

Käsittelijät ajetaan `host.run()`-säikeessä; komentoja (`w.setText(...)` jne.) voi lähettää mistä säikeestä
tahansa. Suurille taulukoille (satoja tuhansia rivejä) kirjoita SQLite-tiedosto `host.cacheDir()`-kansioon ja
käytä `Ui.table(...).sqlite("tiedosto.sqlite", "SELECT ...")` – data ei kulje socketin kautta. Ohjeet ja
turvarajat: protokolla luku 5. (JDK:ssa ei ole SQLite-ajuria; lisää esim. sqlite-jdbc moduulin omaan projektiin.)

## Oliotyöpöytä (ikonit, säiliöt, raahaus)

Isäntään on sisäänrakennettu PKDesktopin oliotyöpöytä: ikonit työpöydällä, **säiliöt avautuvat ikkunoiksi**,
ikoneja raahataan säiliöstä toiseen (**siirto on oletus, Ctrl kopioi**) ja kohde korostuu vihreänä/punaisena
sen mukaan, hyväksyykö se tyypin. Isäntä piirtää ja siirtelee; **Java-moduuli omistaa tiedot ja säännöt**:

```java
DesktopApi desk = host.desktop();
desk.type("henkilö").icon("user.png").creatable().define();
desk.type("ryhmä").icon("group.png").container().accepts("henkilö").creatable().define();
desk.add("g1", "ryhmä", "users");                       // olio työpöydälle
desk.add("p1", "g1", "henkilö", "Matti", null, null);   // olio säiliöön

desk.onDrop(drop -> {                                   // käyttäjä pudotti ikonin
    desk.move(drop.itemId(), drop.targetId(), drop.x(), drop.y());
    drop.accept();                                      // tai drop.reject()
});
desk.onOpen(id -> ...);                                 // ei-säiliön kaksoisklikkaus
desk.onDeleteRequest(id -> ...);                        // valikko "Poista…" tai Delete
desk.onCreateRequest(req -> ...);                       // valikko "Uusi …"
host.prompt("Määrä", "Montako?", "1", answer -> ...);   // kysymys pudotuksen yhteydessä
```

Täydellinen esimerkki (ryhmä + henkilö kysyy roolin, tilaus + tuote kysyy määrän ja laskee summan):
[`src/pkdesktop/demo/ObjectDesktopDemo.java`](../examples/pkdesktop/src/pkdesktop/demo/ObjectDesktopDemo.java). Protokolla: luku 7.
Isäntä tarkistaa pudotuksen perussäännöt itse (tyyppi, sykli, sama moduuli), joten moduuli saa vain mahdolliset
pudotukset – mutta tarkistaa silti omat sääntönsä.

## QML-ulkoasu

Ikkunan tai täysruudun näkymän sisällön voi kirjoittaa **QML:nä**: `Ui.qml("ui", qmlTeksti).data(Map.of("count", 0))`. Ulkoasu ja animaatiot ovat QML:ää,
logiikka Javaa: QML näkee vain `host.data` (moduulin asettamat arvot, sitovat) ja `host.send(nimi, arvo)` (tapahtuma Javalle, `onQmlEvent`). Isäntä ajaa QML:n
rajatussa moottorissa (sallitut importit, ei verkkoa eikä tiedostoja). Esimerkki: [`QmlDemo`](../java/src/qonduit/demo/QmlDemo.java); protokolla: luku 13. PKDesktopin kirjautuminen, tervetuloruutu ja **olion kenttälomake**
ovat QML:ää ([`spec/qml/form.qml`](../examples/pkdesktop/spec/qml/form.qml), logiikka [`FormUi`](../examples/pkdesktop/src/pkdesktop/app/FormUi.java)): vierityslista, Tab/Enter-navigointi,
kumoa/tee uudelleen, kopioi/liitä-valikko, kentän lajin mukaiset muokkaimet ja tarkistukset (luku, monirivinen, kuvan esikatselu), kentän
nimeäminen paikan päällä sekä poisto kumoamisineen. **Raportti-, vahvistus- ja kysymysikkunat** ovat myös QML:ää ([`spec/qml/dialog.qml`](../examples/pkdesktop/spec/qml/dialog.qml), [`Dialogs`](../examples/pkdesktop/src/pkdesktop/app/Dialogs.java)): teemaan sopiva ulkoasu,
Enter = oletuspainike, Esc = peruutus, reunuksen sulkupainike = peruutus, pitkä teksti vierittyy ja kysymysikkunassa on tekstikenttä; ikkunat avautuvat keskelle (`create_window`in `center`).
Isännän omat `message_box`- ja `prompt`-komennot ovat edelleen muiden moduulien käytettävissä. **Sammutusvahvistus** (Käynnistä → Sammuta, Alt+F4, `request_shutdown`)
on QML-ikkuna, jonka moduuli lähettää (`set_shell_qml`, [`spec/qml/shutdown.qml`](../examples/pkdesktop/spec/qml/shutdown.qml), `ShutdownDialog` Shell.cpp:ssä): värit teemasta, tekstit kielipaketista, kohdistus aluksi
turvallisessa vaihtoehdossa (Ei), Esc ja Enter eivät sammuta; ilman moduulin QML:ää käytetään Qt:n tavallista valintaikkunaa. Lomaketta ohjataan testeissä komennoilla `debug_qml_type`, `debug_qml_key` ja `debug_qml_invoke`.

**Tehtäväpalkki, Käynnistä-valikko, sammutusvahvistus, olion nimen muokkain, uuden olion nimikysely, kontekstivalikot, ikkunoiden kehykset, ikonipaneeli, tilarivi, raahauksen haamu, vihjeet, taustakuva ja isännän viesti- ja kysymysikkunat** ovat QML:ää, jonka moduuli lähettää socketin yli (`set_shell_qml`, protokolla 13.6; [`spec/qml/taskbar.qml`](../examples/pkdesktop/spec/qml/taskbar.qml),
[`spec/qml/startmenu.qml`](../examples/pkdesktop/spec/qml/startmenu.qml), [`spec/qml/rename.qml`](../examples/pkdesktop/spec/qml/rename.qml), [`spec/qml/newname.qml`](../examples/pkdesktop/spec/qml/newname.qml), [`spec/qml/contextmenu.qml`](../examples/pkdesktop/spec/qml/contextmenu.qml), [`spec/qml/windowframe.qml`](../examples/pkdesktop/spec/qml/windowframe.qml), [`spec/qml/iconpane.qml`](../examples/pkdesktop/spec/qml/iconpane.qml), Java [`ShellUi`](../examples/pkdesktop/src/pkdesktop/app/ShellUi.java)): isäntä ei lue niitä itse, vaan antaa tilan (ikkunat, työtilat, värit)
ja toteuttaa tapahtumat. Ilman moduulia (tai sen päätyttyä) isäntä käyttää omia varavaihtoehtojaan. Aloitusruutu (`Splash`) on isännän oma, koska se näkyy ennen kuin mikään moduuli on yhdistänyt; `create_window`-komponentit ovat protokollan natiiveja widgettejä (QML-vaihtoehto: `qml`-komponentti).
Usean näytön asetuksessa kuori peittää kaikki näytöt (`--monitors` antaa näytöt käsin), ks. protokolla 12.3b.

**Ilmoitusalue (system tray)**: StatusNotifierItem (D-Bus; kuvakkeet, vihjeet, `dbusmenu`-valikot, klikkaukset ja pyörä) ja XEmbed (vanhat ohjelmat) näkyvät tehtäväpalkin QML:ssä, ks.
protokolla luku 13.7. Isäntä on StatusNotifierWatcher, jos toista ei ole; työpöytäympäristön watcherin kanssa se toimii asiakkaana. `--no-tray` / `QONDUIT_TRAY=0` poistaa sen. Riippuvuus: `libqt6dbus6`.

## Lähdekoodin rakenne (`host/src`)

| Tiedostot | Sisältö |
|---|---|
| `main.cpp`, `Server.cpp`, `ServerWindows.cpp` | käynnistys ja valinnat; palvelin, yhteys ja viestien jako; ikkunat, näkymät, ikkunanhallintakomennot, viesti- ja kysymysikkunat, oliokomennot (`ServerInternal.h`: testikomentojen konteksti `DebugCtx`) |
| `ServerDebug.cpp`, `ServerDebugQml.cpp`, `ServerDebugPane.cpp` | testikomennot (vain `--allow-debug`): jako ja yleiset tila- ja valikkokomennot, QML-näkymien ohjaus, ikonipaneelin ja syötteiden ohjaus |
| `Shell.cpp`, `Desktop.cpp`, `Splash.cpp` | kuori (ikkunat, sammutus, väylät), työpöytäalue ja taustakuva, aloitusruutu (`ShellInternal.h` jaetut include-rivit); tehtäväpalkki on oma ylätason ikkunansa kehysten päällä |
| `FrameWindow.cpp/.h` | ikkunan kehys: jokaisella ikkunalla (ohjelmien ja moduulien) on oma ylätason X-ikkuna (`FrameWindow`), jonka koostaja näkee erikseen; `FrameRegistry` pitää luettelon ja aktiivisen ikkunan. Sijainti on työpöydän viewportin koordinaateissa |
| `TaskBar.cpp`, `TaskBarTray.cpp`, `TaskBarStartMenu.cpp` | tehtäväpalkki (QML-synkronointi, kello, tehtävät), ilmoitusalueen painikkeet ja upotusalueet, Käynnistä-valikko |
| `WindowManager.cpp` + `WindowManager{Api,Hints,Workspaces,Keys,Tray}.cpp` | X11-ikkunanhallinta: ydin (tapahtumat), komennot ja säännöt, kokovihjeet ja koko ruutu ja telakat, työtilat, pikanäppäimet, XEmbed ja ARGB-kuvakkeet (`WindowManagerInternal.h` jaetut määritykset) |
| `WindowFrame.cpp` | ikkunan QML-kehys, koonmuutos reunoista, usean näytön suurennus |
| `ItemPane.cpp`, `ItemPaneRename.cpp`, `ItemPaneQml.cpp`, `ContainerView.cpp` | ikonipaneeli: asettelu, valinta ja syötteet; nimen muokkaus; QML-piirto; säiliön ikkuna (`ItemPaneInternal.h`: ikoni, haamu, vierityspalkki) |
| `ObjectDesktop.cpp`, `Scene.cpp`, `ObjectDesktopMenus.cpp`, `ObjectDesktopOverlays.cpp`, `ObjectDesktopIcons.cpp` | olio-työpöytä: tyypit, oliot, pudotus ja poisto; olioiden malli (`Scene`); valikot ja kontekstivalikko; haamu, vihje, tilarivi ja nimikysely; kuvakkeet (`ObjectDesktopInternal.h`) |
| `UiBuilder.cpp`, `Screens.cpp` | moduulin ikkunoiden komponentit, täysruudun näkymät |
| `QmlView.cpp`, `QmlDialog.cpp`, `ShellQml.cpp` | QML-näkymä ja hiekkalaatikko, QML-dialogi, moduulien QML-kerrokset (`set_shell_qml`) |
| `TrayHost.cpp`, `Theme.cpp`, `Menus.cpp` | StatusNotifierItem-väylä, teema ja kielipaketti, valikkomallit |

## Työpöydän asetukset (PKDesktop)

PKDesktop-moduuli lukee asetukset tiedostosta `settings.properties` (käyttäjätietojen `host`-kansiossa; `--file`-käynnistyksessä tiedoston vieressä): `zoom` (ikonikoon taso 0–4 = 75–200 %, oletus 1; tallentuu, kun ikonikokoa muutetaan
valikosta tai Ctrl+pyörällä), `tray.hidden` (ilmoitusalueelta piilotettavat ohjelmat, StatusNotifierItemin `Id` pilkuilla erotettuna) ja `tray.order` (kuvakkeiden järjestys `Id`-tunnuksilla). Puuttuva tiedosto = oletukset.

## Moduulit Käynnistä-valikossa

Lisää tiedosto `~/.config/qonduit/modules/varasto.json`:

```json
{"name": "Varasto", "command": ["java", "-jar", "/polku/varasto.jar"], "cwd": "/polku"}
```

Isäntä asettaa käynnistämälleen moduulille ympäristömuuttujan `QONDUIT_SOCKET`.

## Tavallinen työpöytäympäristö (`--session`)

`java -jar examples/pkdesktop/dist/PKDesktop.jar --session` (X-istunnossa `pkdesktop-session`) käynnistää PKDesktopin tavallisena työpöytäympäristönä ilman kirjautumista ja olio-mallia:

- **Käynnistä-valikko** koostuu asennetuista ohjelmista, jotka löytyvät samoista `.desktop`-tiedostoista kuin muissakin työpöytäympäristöissä
  (`$XDG_DATA_HOME/applications`, `$XDG_DATA_DIRS/*/applications`, Flatpak ja Snap): luokittain (Toimisto, Verkko, Pelit…), kielen mukaisin nimin ja kuvakkein.
  `NoDisplay`, `Hidden`, `OnlyShowIn`/`NotShowIn` (ympäristön nimi on `PKDesktop`) ja `TryExec` huomioidaan, `Exec`-kenttäkoodit (`%f %F %u %U %i %c %k`) ja `Terminal=true` toimivat.
  Valikko päivittyy, kun ohjelmia asennetaan tai poistetaan. Lopussa ovat *Kotikansio* ja *Lopeta istunto*.
- **Työpöydällä** ovat työpöytäkansion (`XDG_DESKTOP_DIR` tiedostosta `~/.config/user-dirs.dirs`, esim. `~/Työpöytä`; muuten `~/Desktop`) tiedostot, kansiot ja `.desktop`-ohjelmat.
  Kaksoisklikkaus avaa tiedoston oletusohjelmalla (`xdg-open`), kansion ikkunaksi (sisältö luetaan avattaessa) ja ohjelman käynnistää sen. F2 nimeää, Delete siirtää roskakoriin
  (`$XDG_DATA_HOME/Trash`, freedesktop.org-määritys), raahaus kansioon siirtää (Ctrl kopioi), tiedostonhallinnasta pudotetut tiedostot kopioituvat (ohjelman ikonille pudotettu tiedosto avautuu ohjelmassa),
  tyhjän kohdan valikon *Uusi…* luo tiedoston tai kansion. Levyn muutokset (inotify) näkyvät heti, ja ikonien paikat muistetaan (`~/.config/pkdesktop/positions.properties`).
- **Arkipäivän toiminnot:** roskakori työpöydällä (tyhjä/täysi kuvake, palauta, poista pysyvästi, tyhjennä; raahaus roskakoriin), liitetyt levyt työpöydälle (irrotus valikosta),
  Ctrl+C/X/V tiedostoille (leikepöytä toimii myös muiden ohjelmien kanssa), kopiointi taustalla (iso kopio ei jäädytä työpöytää), hiiren oikean valikot (Avaa ohjelmalla…, Ominaisuudet,
  Avaa pääte tähän, Aseta taustakuvaksi, Näytä piilotetut), taustakuvan vaihto, Käynnistä-valikon haku (kirjoita), Suorita komento (Alt+F2), Lukitse, Keskeytä, Käynnistä uudelleen, Sammuta,
  pikanäppäimet `spec/keys-session.xml` (Super+L lukitus, Ctrl+Alt+T pääte, Super+E tiedostonhallinta, Print kuvakaappaus, äänenvoimakkuus, kirkkaus ja mediatoisto), ilmoitusdaemonin, polkit-agentin ja leikepöytähallinnan (`xfce4-clipman`, `copyq`, `parcellite`…; teksti säilyy, kun kopioinut ohjelma sulkeutuu)
  käynnistys tarvittaessa sekä näytön ja ympäristön tietojen vienti D-Busin aktivoimille ohjelmille.
- **Usea näyttö:** jokaisella näytöllä on oma työpöytä (oma taustakuva ja ikonit; tiedostot kansiossa `<työpöytäkansio>/.PKDesktop/monitor-<näyttö>`), tehtäväpalkki on päänäytöllä, ja päänäytön
  voi valita tyhjän kohdan valikosta ("Aseta päänäytöksi: …"; valinta muistetaan).
- **Loki:** istunnon virheet, isännän kaatumisen jäljet (signaali ja pinon jäljet) ja päättymiskoodi kirjoitetaan tiedostoon `~/.cache/pkdesktop/session.log` (edellinen istunto: `session.log.1`).
- **Väliaikainen vianetsintäloki:** `pkdesktop-session` asettaa `QONDUIT_WM_TRACE=1`, jolloin isäntä kirjaa ikkunanhallinnan ja ohjelmien keskustelun tiedostoon
  `~/.cache/pkdesktop/wm-trace.log` (X11-tapahtumat, ICCCM/EWMH-viestit, koot ja paikat, `_NET_FRAME_EXTENTS`, synteettiset ConfigureNotify- ja Expose-viestit sekä jokaisen ikkunan tila
  0,1, 0,4, 1,5 ja 4 sekunnin kuluttua: X-ikkunan ja Qt-säiliön koot, kartoitustila ja kolmen pisteen väri eli onko sisältö maalautunut). Pois päältä: poista rivi
  skriptistä tai aseta `QONDUIT_WM_TRACE=0`; muualla tiedoston polun voi vaihtaa muuttujalla `QONDUIT_WM_TRACE_FILE`.
- **Automaattinen käynnistys:** `~/.config/autostart/*.desktop` ja `$XDG_CONFIG_DIRS/autostart` käynnistetään istunnon alussa (`--no-autostart` ohittaa).
- Ohjelmat saavat ympäristömuuttujat `XDG_CURRENT_DESKTOP=PKDesktop` ja `XDG_SESSION_DESKTOP=PKDesktop`.

Koodi: `examples/pkdesktop/src/pkdesktop/app/SessionModule.java` (valikko, käynnistys), `FolderDesktop.java` (työpöytäkansio), `AppEntries.java` (.desktop-tiedostot), `FileOps.java` (tiedostotoiminnot, roskakori), `DirWatcher.java` (inotify).

## Ulkoasun ja asetusten muokkaus (käyttäjän oma spec-kansio)

Ikkunakehykset, tehtäväpalkki, valikot ja värit ovat moduulin lähettämää QML:ää ja XML-asetuksia (`spec/`), eivät Qt-tyyliä. Asennetun paketin oletuksia voi ohittaa käyttäjäkohtaisesti
kansiossa `~/.config/pkdesktop/spec/` (tai `$XDG_CONFIG_HOME/pkdesktop/spec/`): kansion tiedosto voittaa paketin oman samannimisen, muut tulevat entiseen tapaan.

```bash
pkdesktop --init-user-spec      # kopioi muokattavat oletustiedostot kansioon (olemassa olevia ei ylikirjoiteta)
```

Muokkaa sitten tiedostoja ja kirjaudu uudelleen; tiedoston poisto palauttaa oletuksen. Yleisimmät:

- `theme.xml`: värit (`frame_active`, `frame_active_text`, `frame_inactive`, `frame_inactive_text`, `taskbar_*`, `accent`…), mitat (`taskbar_height`, `icon_size`…), fontti ja taustakuva
- `qml/windowframe.qml`: ikkunakehyksen ulkoasu (otsikkopalkin korkeus `titleHeight`, reunus `border`, painikkeet)
- `qml/taskbar.qml`, `qml/startmenu.qml`, `qml/contextmenu.qml`, `qml/iconpane.qml`, `qml/wallpaper.qml`: tehtäväpalkki, valikot, ikonipaneeli ja tausta
- `strings.xml` ja `screens.xml`: tekstit; `keys.xml` ja `keys-session.xml`: pikanäppäimet; `menus.xml`: valikot; `windows.xml`: muiden ohjelmien ikkunoiden säännöt

Moduuli kirjoittaa lokiin (`~/.cache/pkdesktop/session.log`) rivin "Käytetään käyttäjän omaa tiedostoa" jokaisesta ohitetusta tiedostosta. Virheellinen QML näkyy samassa lokissa, ja se jättää oletuksen käyttöön.
Muiden ohjelmien omat Qt-asetukset (niiden sisäiset tyylit) määräytyvät erikseen (`QT_QPA_PLATFORMTHEME`, `qt6ct`).

## Testit

**Kaikki kerralla:** `python3 host/tests/run_all.py` ajaa Qonduitin testit (`host/tests/test_*.py`) ja tulostaa
yhteenvedon; paluukoodi 1, jos yksikin epäonnistuu. Valinnat: nimiosat rajaavat testit (`run_all.py selection wm`), `--skip osa`,
`--build` (rakentaa ensin `ant -f build.xml`), `-j 4` (ei-X-testit rinnakkain; X11-testit jakavat pysyvän Xephyrin ja
ajetaan aina peräkkäin), `--retries 1` (epäonnistunut testi ajetaan uudelleen ja läpi menevä merkitään satunnaisesti
epäonnistuvaksi), `--list`, `-v`. Sovellus voi käyttää samaa ajuria omille testeilleen: `run_all.main(dirs=…, java=…, build=…,
required=…)`. Alla yksittäiset testit:

```bash
python3 host/tests/test_protocol.py          # ikkunat, komponentit, taulukot, turvarajat, eristys (40 testiä)
python3 host/tests/test_objects.py           # oliotyöpöytä: oliot, pudotus, säännöt, kopio, poisto (41 testiä)
python3 host/tests/test_screens.py           # täysruudun näkymät: luonti, virheet, sulkeutuminen, siivous (34 testiä)
python3 host/tests/test_qml.py               # QML-komponentti: sidonta, tapahtumat, hiekkalaatikko, QmlDemo (46 testiä)
python3 host/tests/test_virtual.py           # virtualisoidut ikonit: 50 000 olion lisäys, vieritys, valinta, poisto (19 testiä)
python3 host/tests/test_filedrop.py          # tiedostojen pudotus tiedostonhallinnasta ikonille (12 testiä)
python3 host/tests/test_refs.py              # kuvakeviitteet, vihje, container_open, taustalle pudotus, valikon kuvakkeet (23 testiä)
python3 host/tests/test_desktops.py          # usean näytön työpöydät: monitors-tapahtuma, päänäyttö, näytön oma työpöytäsäiliö (Xephyr)
python3 host/tests/test_popupkeys.py         # Käynnistä-valikko oikealla X11-syötteellä: sulkeutuminen, nuolet, haku (Xephyr)
python3 host/tests/test_icons.py             # moduulien omat kuvakkeet: define_icon, rajat, eristys, IconDemo (35 testiä)
python3 host/tests/test_rename.py            # olion uudelleennimeäminen: valikko, F2, muokkauskenttä (15 testiä)
python3 host/tests/test_selection.py         # usean ikonin valinta, valintakehys, ryhmäpudotus ja -poisto (34 testiä)
python3 host/tests/test_shutdown_dialog.py   # sammutusvahvistus (QML): avaus, tekstit, oletus Ei, Esc, Enter, Kyllä (11 testiä)
python3 host/tests/test_shutdown.py          # sammutus signaaleilla, socketin siivous, vanhentunut socket (15 testiä)
python3 host/tests/test_hello.py             # HelloWorld-esimerkki: ikkuna, painike, siisti lopetus (7 testiä)
python3 host/tests/test_wm.py                # X11-ikkunanhallinta Xephyrissä: kohdistus, sulkeminen, tapahtumat, säännöt, TilingDemo (vaatii Xephyr, xdotool, wmctrl, openbox; käyttää pysyvää Xephyriä :77, jota ei suljeta – `PKTEST_DISPLAY` vaihtaa näytön)
```

**PKDesktop-esimerkin testit** ovat kansiossa `examples/pkdesktop/tests/` (ajetaan `examples/pkdesktop`-kansiossa). `python3 tests/run_all.py` ajaa Qonduitin testit, PKDesktopin
omat testit ja Java-testit (`ConformanceTest`, `UserStoreTest`, `SessionTest`; `--no-java` jättää ne pois, `--build` ajaa
`ant jar compile-test`):

```bash
python3 tests/test_module.py                         # PKDesktop-moduuli oikeaa isäntää vasten (34 testiä; vaatii `ant jar`)
python3 tests/test_module_login.py                   # kirjautuminen Java-näkymänä, käyttäjät ja käyttäjäkohtaiset työpöydät (28 testiä)
python3 tests/test_session.py                        # tavallinen työpöytäympäristö: .desktop-ohjelmat, työpöytäkansio, roskakori, leikepöytä, levyt, toiminnot (78 testiä; vaatii `ant jar`)
python3 tests/test_session_monitors.py               # PKDesktop-session usealla näytöllä: näyttökohtaiset kansiot ja päänäytön valinta (Xephyr)
python3 tests/test_userspec.py                       # käyttäjän oma spec-kansio: --init-user-spec ja ohitus (6 testiä; vaatii `ant jar`)
python3 tests/test_launcher.py                       # `java -jar`-käynnistin: isännän löytyminen, siisti sammutus, virheet (11 testiä)
python3 tests/test_menus_module.py                   # PKDesktop-moduulin valikot: kirjautuminen, käynnistys valikosta, types.xml
python3 tests/test_spec_defaults.py                  # spec/theme.xml ja strings.xml vastaavat isännän oletuksia (paitsi nimi)
python3 tests/test_wm_policy.py                      # PKDesktopin ikkunasäännöt (windows.xml) ja politiikka (keys.xml) Xephyrissä
```

Testit ajavat isännän ilman näyttöä (`QT_QPA_PLATFORM=offscreen`). Ne kattavat kättelyn, komponentit ja tapahtumat,
taulukot (myös 100 000 rivin SQLite), turvarajat, moduulin kaatumisen eristyksen sekä oliotyöpöydän (myös pudotuksen
paikalliset säännöt ja 5 000 olion kuorman).

## Turvallisuus

- Socket ja välimuistikansio ovat `$XDG_RUNTIME_DIR/qonduit/` (oikeudet 0700, omistaja tarkistetaan).
- SQLite avataan vain luku -tilassa, vain välimuistikansiosta, vain yhtenä `SELECT`-lauseena.
- Ikkunoita ja komponentteja rajoitetaan (syvyys 16, 5 000 kpl, rivi enintään 16 MiB).
- Protokollassa ei ole tunnistautumista: kuka tahansa saman käyttäjän prosessi voi liittyä moduulina.

## Rajaukset (versio 0.1)

- PKDesktop-moduulissa kentän nimeä ei voi vaihtaa lomakkeessa eikä olion nimeä muuttaa.
- Salasanat kulkevat isännän ja moduulin välillä saman käyttäjän Unix-socketissa; tiedostot eivät ole suojattuja
  käyttöjärjestelmän tasolla (sama rajaus kuin `SPEC.md` luku 5.1).
- Oliotyöpöytä: ei vielä usean ikonin valintaa, nimenmuutosta (F2) eikä pudotusta toisen ikonin päälle
  (vain paneeleihin). Suuri säiliö (5 000 ikonia) avautuu ~0,2 s; useita kymmeniä tuhansia varten ikonit
  pitäisi virtualisoida.
- Ikonit haetaan nimellä `spec/icons/`-kansiosta; moduuli ei voi vielä lähettää omaa kuvaa.
- Komponentit: label, text_input, text_area, button, checkbox, combo_box, table_view, vbox/hbox/group/spacer.
- Ikkunan sulkemista ei voi estää moduulista (vain ilmoitus `window_closed`).
