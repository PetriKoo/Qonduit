# Paketointi – selvitys ja päätökset

*In English: [PACKAGING.md](PACKAGING.md)*

Tavoite: PKDesktop pitää voida viedä toiselle koneelle ja käynnistää siellä ilman rakennusympäristöä. Osat:
Java-jar (`PKDesktop.jar`), C++/Qt-isäntä (`qonduit-host`) ja kielestä riippumaton määrittely (`spec/`).

## Mitä isäntä tarvitsee ajaakseen (mitattu)

`qonduit-host` on pieni (noin 0,5 Mt), mutta linkittyy dynaamisesti yli 80 kirjastoon: Qt 6 (Core, Gui, Widgets, Network,
Sql), ICU, glib, freetype, harfbuzz ja Qt6Networkin vetämät curl, gnutls, krb5 ja ldap. Qt:n SQLite-ajuri
(`libqsqlite.so`) ja X11-liitännäinen (`libqxcb.so`) ladataan ajon aikana, joten ne eivät näy kirjastoriippuvuuksissa.

## Vaihtoehdot

| Vaihtoehto | Koko | Ratkaisu | Päätös |
|---|---|---|---|
| **`.deb`** (Debian, Ubuntu) | ~0,35 Mt | Qt ja Java tulevat distron paketeista; `dpkg-shlibdeps` laskee riippuvuudet isännästä, ajonaikaiset lisätään käsin (`libqt6sql6-sqlite`, QML-moduulit `qml6-module-qtquick*`, JRE) | **valittu** |
| **Siirrettävä `tar.gz`** | ~0,5 Mt | sama asennuspuu ilman asennusta; vaatii Java 21:n ja Qt 6:n ajonaikaiset kirjastot; käynnistin tarkistaa ne ja neuvoo | **valittu** (muille distroille) |
| Kaikki mukana (Qt + JRE) | ~150 Mt | Qt-kirjastot ~98 Mt (ICU-data yksin 32 Mt) + jlink-ajoympäristö 46–57 Mt; sitoo glibc-versioon; `appimagetool` ja `patchelf` puuttuvat | **ei nyt** |
| `jpackage` | ~60 Mt+ | paketoisi vain Java-osan; Qt-ongelma jäisi | **ei** |
| Staattinen Qt | – | vaatii Qt:n rakentamisen lähdekoodista | **ei** |

Ylläpito on kevyintä, kun asennusrakenne on yksi ja sama (`bin/`, `lib/pkdesktop/`, `share/pkdesktop/`), ja sekä
`tar.gz` että `.deb` tehdään samasta puusta (`build-dist.sh`).

## Java-versio

Koodi käännetään **Java 21 -tavukoodiksi** (`javac.source/target=21`), vaikka kehitysympäristössä on JDK 25. Syy:
Java 21 on Ubuntu 24.04:n ja Debian 13:n oletus-JRE, ja Debianin lintian varoittaa uudemmasta tavukoodista.
`--release 21` -käännös on osa `test_package.py`-testiä, koska ant ei estä uudempien JDK-luokkien käyttöä.
Testit on ajettu oikealla Java 21 -ajoympäristöllä.

## Istunto (oma työpöytäympäristö)

`pkdesktop-session` ja `/usr/share/xsessions/pkdesktop.desktop` tekevät PKDesktopista valittavan istunnon
kirjautumisnäkymässä (GDM, LightDM). Isäntä toimii **ilman ikkunointiohjelmaa** (kokeiltu paljaassa X-palvelimessa:
kirjautuminen, työpöytä, valikot, kysymysruudut ja sammutus). Siihen tarvittiin korjaus: ilman ikkunointiohjelmaa
`showFullScreen()` ei venytä ikkunaa, joten isäntä asettaa geometrian itse. Wayland-istuntoa ei ole; sitä varten
tarvittaisiin kioskikompositori (esim. `cage`).

## Käyttö

```bash
ant package                      # dist/pkdesktop-VERSIO-linux-ARCH.tar.gz ja dist/pkdesktop_VERSIO_ARCH.deb
ant deb                          # vain .deb;  ant dist = vain tar.gz
sudo apt install ./dist/pkdesktop_VERSIO_amd64.deb        # asentaa myös Qt:n ja Javan
sudo apt remove pkdesktop                                # poisto (käyttäjien tiedot jäävät ~/.pkdesktop-kansioon)
python3 packaging/test_package.py                        # pakettien testi (sisältää lintianin)
```

Versio on tiedostossa `VERSION` (isäntä, jar ja paketit lukevat sen). Maintainer ja lisenssi ovat tiedostoissa
`packaging/control.in` ja `packaging/copyright`; **lisenssi on vielä määrittelemättä** ennen jakamista.

## Rajaukset

- Vain Linux (amd64 testattu). Qt:n versiovaatimus tulee rakennuskoneen Qt:stä (`libqt6core6t64 (>= 6.10.2)`), joten
  `.deb` sopii samaan tai uudempaan distro-versioon; vanhemmalle distrolle paketti pitää rakentaa siellä.
- Pakettia ei ole asennettu tälle koneelle: tarkistukset ovat purku ja ajo väliaikaiskansiosta, `apt-get -s`-simulaatio
  ja lintian.
- Ei allekirjoitusta eikä pakettivarastoa (`apt`-repositorio).
