# PKDesktop

Käynnistys: `pkdesktop` (kokoruutu) tai `pkdesktop --windowed` (ikkuna). Ensimmäisellä käynnistyksellä luodaan
ensimmäinen käyttäjä. Sulkeminen: Käynnistä → Sammuta.

Vaatimukset: Java 21 tai uudempi sekä Qt 6 -ajonaikaiset kirjastot (Widgets, Network, Sql ja SQLite-ajuri).
Debian/Ubuntu: `sudo apt install default-jre-headless libqt6widgets6 libqt6network6 libqt6sql6 libqt6sql6-sqlite`
(`.deb`-paketti asentaa ne automaattisesti).

Omana työpöytäympäristönä: valitse kirjautumisnäkymässä istunnoksi "PKDesktop" (`pkdesktop-session`, ei ikkunointiohjelmaa).

Tyypit, kentät ja säännöt: `share/pkdesktop/spec/types.xml` (ohje: `share/pkdesktop/spec/SPEC.md`).
Käyttäjien työpöydät tallentuvat kansioon `~/.pkdesktop/users/<tunnus>/`.
