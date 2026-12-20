# PKDesktop – esimerkki Qonduitin käytöstä

*In English: [README.md](README.md)*

PKDesktop on [Qonduitin](../../README.md) päälle Javalla tehty kokonainen työpöytä: esimerkki siitä, mitä Qonduitilla voi
saada aikaan. Komennot ajetaan tässä kansiossa (`examples/pkdesktop`); Qonduit on kaksi tasoa ylempänä (`../..`).

Nopea, käyttöjärjestelmän työpöytää muistuttava **oliotyöpöytä**: oliot (henkilö, tuote, tilaus…) ovat ikoneita,
säiliöt (ryhmä, tilaus…) avautuvat kansion tavoin ikkunoiksi, ja ikoneja raahataan säiliöstä toiseen – **siirto on
oletus, Ctrl kopioi**. Tyypit, kentät, säännöt, yhteenvedot ja pudotuskysymykset määritellään tiedostossa
[`spec/types.xml`](spec/types.xml), ei koodissa.

## Käynnistys

```bash
ant jar                         # rakentaa ensin Qonduitin (../../host/build/qonduit-host, qonduit.jar), sitten PKDesktopin
java -jar dist/PKDesktop.jar    # avautuu kokoruudulle: logo → kirjautuminen → työpöytä
java -jar dist/PKDesktop.jar --windowed      # tavalliseen ikkunaan
```

NetBeansissa **Run** avaa työpöydän ikkunaan (`application.args=--windowed`), ja **Build** rakentaa myös isännän.
Kokoruudusta pääsee pois Käynnistä-valikon *Sammuta*-valinnalla tai Alt+F4:llä. Ensimmäisellä käynnistyksellä
luodaan ensimmäinen käyttäjä; jokaisella käyttäjällä on oma työpöytä (`~/.pkdesktop/users/<tunnus>/`).

Tavallinen työpöytäistunto (ilman kirjautumista ja olio-mallia: Käynnistä-valikko `.desktop`-tiedostoista, `~/Työpöytä`,
roskakori, levyt, usean monitorin tuki): `java -jar dist/PKDesktop.jar --session`.

Vaatimukset: JDK 21+, Ant, CMake, g++ (Ninja suositeltu), xcb ja Qt 6 (Widgets, Network, Sql + SQLite-ajuri, Qml/Quick/QuickWidgets
eli `qt6-declarative-dev`, DBus).
Isäntä etsitään Qonduitin kansiosta (`../../host/build/qonduit-host`); muu sijainti: ympäristömuuttuja `QONDUIT_BIN`.
Käynnistin antaa isännälle resurssikansioksi tämän kansion `spec/`-kansion (`--spec-dir`).

## Paketit

```bash
ant package                                      # dist/pkdesktop-VERSIO-linux-amd64.tar.gz + dist/pkdesktop_VERSIO_amd64.deb
sudo apt install ./dist/pkdesktop_VERSIO_amd64.deb   # asentaa myös Qt:n ja Javan; komento: pkdesktop
```

`.deb` asentaa myös X-istunnon **PKDesktop**, jonka voi valita kirjautumisnäkymässä (oma työpöytäympäristö ilman
ikkunointiohjelmaa). Siirrettävä `tar.gz` puretaan minne tahansa ja käynnistetään `bin/pkdesktop`. Selvitys,
vaihtoehdot ja rajaukset: [`packaging/PAKETOINTI.md`](packaging/PAKETOINTI.md). Versio on tiedostossa `VERSION`.

## Rakenne

| Osa | Mitä se on |
|---|---|
| [`spec/`](spec/SPEC.md) | **Ohjelman idea** kielestä riippumatta: käyttäytyminen, `types.xml`, esimerkkityöpöytä, ikonit, logo, yhteensopivuustestit; protokolla on Qonduitin [`protocol.md`](../../protocol.md) |
| [`../../`](../../README.md) | **Qonduit**, jonka päällä PKDesktop toimii: "tyhmä" C++/Qt-työpöytäisäntä – kokoruutu, ikonit, ikkunat, raahaus, tehtäväpalkki, X11-ikkunanhallinta, ilmoitusalue; ulkoasu on Javan lähettämää QML:ää |
| `src/pkdesktop/` | Java-**moottori**: tyypit, tietomalli, yhteenvedot, tallennus, käyttäjät; käynnistin `PKDesktop` |
| `src/pkdesktop/app/` | PKDesktop-moduuli: moottori isännän päällä (pudotukset, kysymykset, kirjautuminen) |
| `src/pkdesktop/demo/` | PKDesktopin moottoria käyttävä esimerkki (`ObjectDesktopDemo`) |
| `tests/` | PKDesktopin testit Qonduitin päällä ja `tests/run_all.py` (myös Qonduitin testit) |
| [`packaging/`](packaging/PAKETOINTI.md) | `.deb`- ja `tar.gz`-paketointi, käynnistin, X-istunto, man-sivut, pakettitesti |

Isäntä piirtää ja siirtelee; **Java-moduuli omistaa tiedot ja säännöt**. Uuden tyypin lisäämiseen riittää rivi
`spec/types.xml`:ään. Samaa ideaa voi toistaa millä tahansa kielellä: määrittely ja `spec/conformance.xml` ovat
kieliriippumattomia.

## Oppaat

Oppaat:

- Laajentamisopas (kuinka työpöytään koodataan lisää ominaisuuksia): [`docs/opas/`](docs/opas/index.html) (suomeksi) ja [`docs/guide/`](docs/guide/index.html) (English).
- **Make your own desktop** (English): oman työpöydän suunnittelu ja koodaus tyhjästä seitsemässä ajettavassa vaiheessa (esimerkkityöpöytä *Studio*): [`docs/make-a-desktop/`](docs/make-a-desktop/index.html).
- **Build your own Linux desktop environment** (English): PKDesktopin asentaminen kirjautumissessioksi ja LXDE-tasoiset ominaisuudet: [`docs/step-by-step/`](docs/step-by-step/index.html).

Sivustot rakennetaan lähteistä kansiossa `docs/src/` (sivut kielittäin: `docs/src/fi/`, `docs/src/en/`; järjestys ja tiedostonimet: `site.json`; yhteinen `style.css`):

```bash
python3 docs/build.py           # rakentaa docs/opas ja docs/guide
python3 docs/build.py --check   # tarkistaa, että tulosteet vastaavat lähteitä, kielten sivut täsmäävät ja linkit ovat ehjiä
python3 docs/check_guide_code.py [--e2e]   # Step by step -oppaan Java-muutokset: soveltuvatko ja kääntyvätkö; --e2e ajaa ne oikeaa isäntää vasten (Xephyr :77)
python3 docs/check_making.py [--test]      # Make your own desktop -oppaan vaiheet 1–7: kääntyvätkö; --test ajaa jokaisen vaiheen testin oikeaa isäntää vasten
```

Muokkaa vain `docs/src/`-tiedostoja – tulostekansiot ylikirjoitetaan.

## Testit

```bash
ant jar                                          # moduuli-, käynnistin- ja pakettitestit vaativat jarin
python3 tests/run_all.py -j 4 --retries 1   # kaikki testit (Qonduit, PKDesktop, Java) yhteenvedolla (X11-testit sarjassa)
python3 ../../host/tests/test_menus.py    # yksittäinen Qonduit-testi
python3 tests/test_module.py               # yksittäinen PKDesktop-testi
```

X11-/ikkunanhallintatestit tarvitsevat Xephyrin (pysyvä instanssi :77), xdotoolin ja wmctrl:n; muut ajetaan ilman näyttöä.
Java-moottorin testit (`test/pkdesktop`: ConformanceTest, UserStoreTest, SessionTest) kuuluvat samaan ajoon.
Työohjeet ja turvallisen testauksen säännöt: [`CLAUDE.md`](../../CLAUDE.md). Yksityiskohdat: [`../../host/README.md`](../../host/README.md).
