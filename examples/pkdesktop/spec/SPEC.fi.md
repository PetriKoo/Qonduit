# PKDesktop – ohjelman idea ja määrittely

*In English: [SPEC.md](SPEC.md)* – englanninkielinen versio on ajantasainen; tämä suomenkielinen kopio voi olla jäljessä.

Tämä dokumentti kuvaa, **mitä ohjelma tekee**, riippumatta ohjelmointikielestä. Java-toteutus
(`src/pkdesktop/`) on yksi *vertailutoteutus*. Saman idean voi toistaa millä tahansa kielellä, jos
se noudattaa tätä määrittelyä ja läpäisee `conformance.xml`-testit.

Tiedostot tässä kansiossa:

| Tiedosto | Sisältö |
|---|---|
| `SPEC.md` | tämä dokumentti |
| `types.xml` | tyyppimääritykset (ohjelman sovelluskohtainen osa) |
| `demo.xml` | esimerkkityöpöytä, kun tallennettua ei ole |
| `icons/` | tyyppien ikonikuvat |
| [`../../protocol.md`](../../../protocol.md) | Qonduit-isännän ja moduulien protokolla (C++/Qt-isäntä `../../host/`; Qonduit on oma projektinsa) |
| `logo.png`, `logo-mark.png` | logo (merkki + nimi, tummalle taustalle) ja pelkkä merkki |
| `conformance.xml` | kielestä riippumattomat testitapaukset |

---

## 1. Idea

Sovellus muistuttaa työpöytäympäristöä eikä tavallista tietokoneohjelmaa. Sovelluksen tiedot ovat
**olioita**, jotka näkyvät **ikoneina**:

- Olio on kuin *tiedosto*: ikoni, jonka kaksoisklikkaus avaa sen tiedot.
- **Säiliö** on kuin *kansio*: olio, joka sisältää muita olioita. Se avautuu ali-ikkunaksi, jossa sisältö
  näkyy ikoneina.
- Olioita siirretään raahaamalla ikoni toisen säiliön ikkunaan.

Mitä oliot ovat (ihminen, tuote, tilaus…), ei ole ohjelmassa kovakoodattu vaan määritelty
**tyypeillä** (`types.xml`). Esimerkit *group + person* (ryhmä + henkilö) ja *order + product* (tilaus + tuote) ovat vain esimerkkejä
samasta kehyksestä.

## 2. Käyttöliittymän käyttäytyminen

### 2.1 Työpöytä ja ikkunat
- Päänäkymä on **työpöytä**: juurisäiliö (nimi `Desktop`, tyyppi `desktop`), joka hyväksyy kaikki tyypit.
  Sitä ei näytetä ikonina eikä sitä voi poistaa.
- Säiliön sisältö näytetään *paneelissa* ikoneina. Ikoni = kuva (tyypin ikoni) + nimi alla.
- Kaksoisklikkaus (vasen painike) säiliöikonia avaa säiliön **ali-ikkunaksi** (siirrettävä,
  suurennettava, pienennettävä, suljettava) työpöydän päälle. Sama olio ei aukea kahta kertaa: jo auki
  oleva ikkuna tuodaan etualalle (ja palautetaan, jos pienennetty). Ikkunat ovat aina ikonien päällä.
- Kaksoisklikkaus ei-säiliötä: jos tyypillä on **toiminto** (4.5), se suoritetaan; muuten avautuu
  **kenttälomake** (2.5).
- Säiliön ikkunan alareunassa näytetään tyypin **yhteenveto** (4.3), jos tyypillä on sellainen.
  Yhteenveto päivitetään aina, kun jokin tallennettava muutos tapahtuu.

### 2.2 Asettelu
- Ikonilla on joko **oma paikka** (x, y paneelin koordinaateissa) tai ei. Ilman paikkaa ikoni asetellaan
  automaattisesti: vasemmalta oikealle, rivi vaihtuu kun paneelin leveys ylittyisi. Välit 5 px.
- Raahaus asettaa ikonille oman paikan. Oma paikka tallennetaan.

### 2.3 Raahaus ja pudotus
- Vasemmalla painikkeella raahaus alkaa, kun hiiri on siirtynyt vähintään **4 px** painalluksesta
  (pienempi liike on klikkaus). Raahauksen ajan ikoni on kaikkien ikkunoiden päällä.
- Vapautuspaikan **kohdepaneeli** on se paneeli, jonka päällä hiiri on (ikoni itse ei vaikuta valintaan).
  Jos hiiri ei ole minkään paneelin päällä, kohde on ikonin oma paneeli.
- **Siirto on oletus**, **Ctrl pohjassa vapautushetkellä tekee kopion**.
- Pudotus **hylätään** (ikoni palaa alkuperäiselle paikalleen, mitään ei muutu), jos
  1. kohdesäiliö ei hyväksy olion tyyppiä (4.2), tai
  2. olio on säiliö ja kohde on se itse tai jokin sen sisällä oleva säiliö (sykli), tai
  3. pudotuskoukku (4.4) peruu.
- **Siirto** toiseen paneeliin: olio poistetaan vanhasta säiliöstä ja lisätään uuteen pudotuskohtaan.
  **Siirto samaan paneeliin**: vain paikka muuttuu (koukkua ei ajeta).
- **Kopio**: alkuperäinen palaa paikalleen ja kohteeseen lisätään kopio pudotuskohtaan.
  Kopio on **syväkopio**: kentät kopioidaan, säiliön sisältö kopioidaan rekursiivisesti paikkoineen.
  Kopiolla ei ole yhteyttä alkuperäiseen.
- Koukku (4.4) ajetaan siirrossa toiseen säiliöön, kopioinnissa (myös samaan säiliöön) ja valikon
  luonnissa; kopioinnissa se ajetaan **kopiolle**, ei alkuperäiselle.

### 2.4 Valikot (oikea painike)
- **Tyhjä kohta paneelissa**: valikko *Uusi `<tyyppi>`…* jokaiselle rekisteröidylle tyypille, jonka
  säiliö hyväksyy (tyyppien järjestys = `types.xml`-järjestys). Valinta kysyy nimen (tyhjä/peruttu = ei
  luoda), luo olion tyypin oletuskentillä, ajaa koukun (peruminen = ei luoda) ja sijoittaa olion
  napsautuskohtaan.
- **Ikoni**: tyypin `<menu>` (oletus: *Open*, *Rename…* ja *Delete…*). Poisto kysyy varmistuksen, sulkee olion ja sen sisällön ikkunat ja
  poistaa olion säiliöstään (sisältö poistuu mukana).

### 2.5 Kenttälomake
Lomake on tämän luvun mukaan **QML-näkymä** Qonduit-toteutuksessa (`spec/qml/form.qml`, `FormUi`); käyttäytyminen on kieliriippumatonta:
- Kenttä riviksi: nimi, arvo ja kentän lajin mukainen muokkain (2.5.2); vierityslista, Tab siirtää kentästä toiseen, Enter seuraavaan.
- Muokkaus kirjoitetaan olioon ja tallennetaan heti (viiveellä < 0,2 s ja kohdistuksen poistuessa); lomake näyttää hetken "Tallennettu".
- **Kumoa/tee uudelleen** (Ctrl+Z, Ctrl+Shift+Z) ja leikkaa/kopioi/liitä-valikko (oikea painike) kuuluvat jokaiseen tekstikenttään.
- **Nimeäminen paikan päällä:** kentän nimen vieressä oleva painike (tai nimen kaksoisnapsautus) muuttaa nimen muokattavaksi; Enter vahvistaa, Esc peruu;
  virhe (2.5.1) näkyy kentän alla eikä kysymysikkunaa tarvita.
- **Poisto ja kumoaminen:** vapaan kentän poisto-painike poistaa kentän heti ja näyttää palkin "Kenttä "x" poistettu – Kumoa" (10 s); kumoaminen palauttaa
  kentän arvoineen samaan kohtaan. Tyypin määrittelyyn kuuluvaa kenttää (2.5.1) ei voi nimetä uudelleen eikä poistaa; painikkeet ovat pois käytöstä ja vihje kertoo syyn.
- **Uusi kenttä:** nimi- ja arvokenttä sekä painike lomakkeen alareunassa (Ctrl+N siirtää nimikenttään); kelpaamaton, jo olemassa oleva tai tyypin
  kentän nimi (2.5.1) näytetään virheenä kentän alla, ja lisäys onnistuessa uusi kenttä saa kohdistuksen.
- **Tarkistus:** `number`-kentän virheellinen arvo saa punaisen reunuksen ja huomautuksen, mutta tallennetaan (2.5.2). Kuvakenttä näyttää esikatselun.
- Lomake näyttää aina tyypin oletuskentät: puuttuva kenttä lisätään tyhjänä.
- Taulukkomuotoisessa toteutuksessa (Kenttä, Arvo) jokainen muutos kirjoitetaan heti olioon: kenttälista rakennetaan taulukosta uudelleen
  järjestyksessä, rivit joiden nimi on tyhjä (trimmauksen jälkeen) jätetään pois, ja ikkunaa suljettaessa kesken oleva solun muokkaus viedään oliolle ensin.

### 2.5.1 Uudelleennimeäminen
- **Olio**: ikonin valikon *Nimeä uudelleen…* tai F2 avaa nimen muokkauksen ikonin kohdalla; Enter vahvistaa, Esc peruu ja
  muualle napsautus vahvistaa. Nimi trimmataan; tyhjä, yli 128 merkin tai ohjausmerkkejä sisältävä nimi hylätään (muutosta ei
  tehdä). Samannimisiä olioita saa olla. Nimenmuutos tallennetaan heti ja päivittää ikonin, säiliön ikkunan otsikon ja
  kenttälomakkeen otsikon.
- **Kenttä**: kenttälomakkeella nimi muutetaan paikan päällä (2.5). Kenttä pitää järjestyksensä ja arvonsa. Nimi trimmataan
  (1–64 merkkiä, ei ohjausmerkkejä). Hylkäysperusteet tässä järjestyksessä: virheellinen uusi nimi, vanhaa kenttää ei ole, nimi
  ei muutu (ei virhe, ei muutosta), **tyypin määrittelyyn kuuluva kenttä** (jokin tyypin `<field>`, pudotuskysymys tai yhteenveto
  viittaa siihen nimellä; sitä ei voi nimetä uudelleen eikä muuta kenttää voi nimetä sen nimiseksi), uusi nimi on jo käytössä.
  Käyttäjän lisäämät vapaat kentät voi nimetä uudelleen.

### 2.5.2 Kentän laji (`<field kind="…">`)
Kenttälomake valitsee muokkaimen ja tarkistuksen kentän lajin mukaan (arvo on silti aina teksti, luku 3):
- `text` (oletus): yksirivinen teksti.
- `number`: luku (4.1: pilkku tai piste desimaalierottimena). Lomake merkitsee virheelliseksi arvon, jota ei voi jäsentää luvuksi; tyhjä arvo kelpaa.
  Tarkistus **ei estä tallennusta**: arvo tallennetaan sellaisenaan (yhteenveto ohittaa jäsentymättömän arvon, 4.3).
- `multiline`: monirivinen teksti.
- `image`: tyypin kuvakenttä (4.6) on aina tätä lajia: lomake näyttää kuvan esikatselun, kun arvo osoittaa kelvolliseen kuvaan. Sitä ei voi antaa `kind`-attribuutilla.
Käyttäjän lisäämät vapaat kentät ovat lajia `text`. Tuntematon `kind` on virhe määrityksiä luettaessa. Kentän laji tarkistetaan myös uudelleennimeämisessä
vain tyypin kentille (2.5.1): laji kuuluu tyypin määrittelyyn.

### 2.6 Tallennus
- Työpöytä tallennetaan (muoto: luku 5) **jokaisen muutoksen jälkeen** (siirto, kopio, luonti,
  poisto, kenttämuutos) ja ohjelmaa suljettaessa. Tallennus kirjoitetaan ensin väliaikaistiedostoon ja
  siirretään sitten paikalleen, ettei katkennut tallennus riko vanhaa.
- Käynnistyksessä ladataan tallennettu työpöytä. Jos tiedostoa ei ole tai se on virheellinen,
  käytetään `demo.xml`-tiedoston sisältöä. Virheellistä tiedostoa ei saa ladata osittain.

### 2.7 Käynnistys ja kirjautuminen
Ohjelma avautuu **kokoruudulle** (ikkunaton, koko näyttö). Vaihtoehtoinen ikkunatila on kehitystä varten.
Käynnistys etenee vaiheittain samassa ikkunassa:
1. **Aloitusruutu**: täysin musta tausta, jonka keskellä `logo.png` häivytetään näkyviin (noin 1,5 s),
   pidetään (noin 1,3 s) ja häivytetään pois (noin 0,9 s). Klikkaus tai näppäin ohittaa ruudun.
2. **Kirjautuminen**: taustakuva (2.8), ylhäällä iso kellonaika ja päivämäärä, keskellä tumma
   lasimainen kortti: merkki (`logo-mark.png`), otsikko, **Käyttäjätunnus** ja **Salasana** sekä painike
   *Kirjaudu*. Oikeassa alakulmassa *Sammuta*.
   - Tunnus esitäytetään viimeksi kirjautuneella; silloin kohdistus on salasanakentässä.
   - Väärä tunnus tai salasana: sama viesti molemmille (*Väärä käyttäjätunnus tai salasana.*, ei
     paljasta kumpi oli väärin), salasanakenttä tyhjennetään ja painike on pois käytöstä noin 1 s.
     Tuntemattomalle tunnukselle lasketaan silti salasanatiiviste, ettei vastausaika paljasta tunnuksen
     olemassaoloa.
   - **Kun käyttäjiä ei ole** (ensimmäinen käynnistys), näkymä on suoraan *luontitilassa*: tunnus,
     salasana ja salasana uudelleen, painike *Luo käyttäjä*. Myöhemmin luontitilaan pääsee linkistä
     *Luo uusi käyttäjä*. Luonti kirjaa käyttäjän heti sisään. Säännöt: luku 5.1.
3. **Tervetuloruutu**: musta tausta, merkki ja teksti *Tervetuloa, `<tunnus>`* (noin 1,7 s, ohitettavissa).
4. **Työpöytä** (2.8).

> Qonduit-isännässä sama käynnistys ja kirjautuminen toimii niin, että moduuli rakentaa ruudut isännän täysruudun
> näkymistä ja tarkistaa tunnukset itse (`../../protocol.md` luku 8, tekstit `screens.xml`); käyttäytyminen (tervetuloruutu, viive väärän salasanan jälkeen, luontitila
> ensimmäisellä käynnistyksellä, uloskirjautuminen valikosta) on tässä luvussa kuvattu.

### 2.8 Työpöytäympäristön ulkoasu
Työpöydän pitää näyttää ja tuntua käyttöjärjestelmän työpöydältä, ei tavalliselta ohjelmaikkunalta:
- **Taustakuva**: tumma liukuväri pehmeine värihehkuineen koko ruudun alalla (sama kuin kirjautumisessa).
  Pääpöydän ikonit ja niiden tekstit ovat vaaleita. Kansioikkunoissa tausta on vaalea ja ikonit tummia.
- **Tehtäväpalkki** ruudun alareunassa (noin 48 px korkea):
  - vasemmalla *Käynnistä*-painike (merkki + teksti), joka avaa valikon painikkeen yläpuolelle: käyttäjän
    nimi (ei valittavissa), *Kirjaudu ulos*, *Sammuta*;
  - keskellä painike jokaiselle auki olevalle ikkunalle avaamisjärjestyksessä (nimi, enintään 20 merkkiä).
    Aktiivinen ikkuna on korostettu. Painikkeen painallus: pienennetty → palautetaan ja aktivoidaan;
    aktiivinen → pienennetään; muu → tuodaan etualalle ja aktivoidaan;
  - oikealla kellonaika (`HH:mm`) ja sen alla päivämäärä (`ddd d MMM yyyy`), päivittyvät itsestään.
- **Ikkunan pienennys** piilottaa ikkunan (ei jää kuvakkeeksi työpöydälle); sen saa takaisin
  tehtäväpalkista tai avaamalla olion uudelleen.
- **Kirjaudu ulos**: tallennus, kaikkien ikkunoiden sulkeminen, paluu kirjautumiseen.
  **Sammuta** (myös ikkunan sulkeminen, esim. Alt+F4): kysyy varmistuksen, tallentaa ja sulkee ohjelman.
  Kirjautumisnäkymän *Sammuta* sulkee ilman kysymystä.
- Dialogien napit ovat *Yes*, *No*, *OK* ja *Cancel*. PKDesktopin käyttöliittymä on englanniksi; tekstit ovat tiedostoissa `strings.xml`, `screens.xml`, `menus.xml` ja `types.xml`.

## 3. Tietomalli

```
Item      nimi: teksti          (ei muutu luonnin jälkeen)
          tyyppi: ItemType
          kentät: järjestetty kuvaus  teksti → teksti
          paikka: (x, y) tai ei mitään
Container on Item, lisäksi: lapset: järjestetty lista Item-olioita
ItemType  id, ikonin tiedostonimi, container: tosi/epätosi,
          hyväksytyt tyypit (vain säiliölle; tyhjä = kaikki),
          oletuskentät: lista nimiä, [kuvakekenttä], [yhteenveto], [pudotuskoukku], [toiminto]
```

- **Identiteetti**: olio on oma yksilönsä, vaikka nimi ja kentät olisivat samat. Sama olio on
  korkeintaan yhdessä säiliössä kerrallaan.
- Uusi olio saa tyypin oletuskentät tyhjinä arvoina, tyypin määrittelyjärjestyksessä.
- Kentän arvo on aina teksti; tulkinta (esim. luku) tehdään vasta käytettäessä (4.1).

## 4. Tyyppimääritykset (`types.xml`)

```xml
<pkdesktop-types version="1">
  <type id="…" icon="tiedosto.png" container="true|false" accepts="id1, id2">
    <field name="…" kind="text|number|multiline"/>   <!-- 0..n oletuskenttää; kind valinnainen (oletus text), SPEC.md 2.5.2 -->
    <icon-field name="Image"/>              <!-- valinnainen: kentän arvo on olion oma kuvake (4.6) -->
    <summary template="…" of-type="id" incomplete="…">      <!-- vain säiliö, valinnainen -->
      <value name="…" op="count|sum" of="…" format="number|money"/>
    </summary>
    <on-drop>                               <!-- vain säiliö, valinnainen -->
      <ask field="…" kind="text|positive-number" question="…"
           default="…" required="true|false" error="…"/>
    </on-drop>
    <action kind="count-report"/>           <!-- vain ei-säiliö, valinnainen -->
    <menu>                                  <!-- ikonin oikean painikkeen valikko, valinnainen -->
      <item id="open" label="Open"/>        <!-- id open ja delete: isäntä suorittaa; muut tulevat moduulille -->
      <separator/>  <header label="..."/>
    </menu>
    <background-menu>                       <!-- vain säiliö: tyhjän kohdan omat kohdat, valinnainen -->
      <item id="jarjesta" label="Järjestä"/>
    </background-menu>
  </type>
</pkdesktop-types>
```

- `id` on yksilöllinen. `container` oletus epätosi. `accepts` on pilkuilla erotettu lista tyyppien
  id:itä (välilyönnit reunoilta pois); puuttuva tai tyhjä = kaikki. Tuntematon id on virhe.
- Tyyppien **järjestys** tiedostossa on valikkojärjestys. Ikonin kuva on `icons/`-kansiossa; jos
  kuvaa ei löydy, näytetään harmaa paikkamerkki (ohjelma ei saa kaatua).
- Tuntematon `kind`, `op` tai `format` on virhe, josta ohjelma ilmoittaa käynnistyksessä.
- `<menu>` korvaa ikonin oletusvalikon (*Open*, *Rename…*, *Delete…*); jos sitä ei ole, käytetään oletusta. Valikon kohdan `id` ja `label` ovat pakollisia.

### 4.1 Lukujen jäsennys
Kentän teksti tulkitaan luvuksi näin:
1. Poista kaikki merkit, jotka eivät ole `0-9 , . -`.
2. Korvaa `,` merkillä `.`.
3. Tuloksen pitää täsmätä lausekkeeseen `^-?(\d+\.?\d*|\.\d+)$`, muuten arvo on **virheellinen**.

Esim. `4,50 €` → 4.50, `1.234,50` → virheellinen, tyhjä → virheellinen.
Laskenta tehdään **tarkalla desimaaliaritmetiikalla** (ei binäärisellä liukuluvulla), jotta
`0,1 + 0,2 = 0,3` kaikissa toteutuksissa.

### 4.2 Hyväksyntä
Säiliö hyväksyy olion, jos sen tyypin `accepts`-lista on tyhjä tai sisältää olion tyypin.

### 4.3 Yhteenveto
`template` on teksti, jossa on paikanvaraajia `{nimi}`:
- `{nimi}` = jonkin `<value>`-elementin arvo, `{incomplete}` = ks. alla. Muu teksti kopioidaan sellaisenaan.

**Rivit**: säiliön *suorat* lapset. Jos `of-type` on annettu, vain sen tyyppiset.

Jokainen `<value>`:
- `op="count"`: rivien määrä.
- `op="sum"`: summa lausekkeesta `of` yli rivien. `of` on tekijöiden tulo, tekijät erotettu `*`:llä.
  Tekijä on `Kenttä` tai `Kenttä?oletus`. Tekijän arvo = rivin kentän arvo luvuksi (4.1); jos kenttä
  puuttuu tai on tyhjä (pelkkiä välilyöntejä = tyhjä), käytetään oletusta (jos annettu, muuten rivi on epätäydellinen); jos arvo on
  virheellinen, rivi on epätäydellinen. Esim. `Price*Quantity?1`.
- `format`: `number` = tarkka arvo ilman turhia nollia ja ilman eksponenttia, desimaalierotin `.`
  (4 → `4`, 1.50 → `1.5`); `money` = pyöristys kahteen desimaaliin (puoli pyöristetään poispäin
  nollasta), desimaalierotin `.`, ei tuhaterottimia (16.7 → `16.70`). Oletus `number`.

**Epätäydelliset rivit**: rivi, jonka jonkin `sum`-arvon tekijä on virheellinen tai puuttuu ilman
oletusta, jätetään pois **kaikista** tämän yhteenvedon arvoista (myös `count`). Paikanvaraaja
`{incomplete}` korvataan `incomplete`-attribuutin tekstillä, jossa `{n}` = epätäydellisten rivien
määrä, kun `n > 0`; muuten tyhjällä.

### 4.4 Pudotuskoukku (`<on-drop>`)
Ajetaan ennen kuin olio lisätään säiliöön (ks. 2.3). Jokainen `<ask>` esitetään vuorotellen
määritysjärjestyksessä:
- Kysymysteksti: `question`, jossa `{item}` = olion nimi ja `{container}` = säiliön nimi.
- Syöttökentän alkuarvo: olion kentän nykyinen arvo, jos ei tyhjä; muuten `default` (tai tyhjä).
- `kind="positive-number"`: vastauksen pitää olla luku (4.1) ja > 0; muuten näytetään `error`-teksti
  ja kysytään uudelleen (alkuarvona edellinen vastaus).
- `kind="text"`: mikä tahansa teksti; tyhjä sallitaan, jos `required="false"` (oletus `true`: tyhjä
  vastaus kysytään uudelleen).
- Hyväksytty vastaus **trimmattuna** tallennetaan olion kenttään `field` (kenttä luodaan, jos puuttuu).
- **Peruutus** (käyttäjä sulkee kysymyksen) peruu koko lisäyksen. Jo hyväksytyt aiemmat vastaukset
  tässä koukussa saavat jäädä.

### 4.5 Toiminnot (`<action kind="…">`)
Ei-säiliön kaksoisklikkaus suorittaa toiminnon. Määritelty toiminto:
- `count-report`: näyttää viestin, jossa on koko työpöydän (rekursiivisesti) oliot tyypeittäin:
  ```
  Desktop contents:
    <tyyppi-id>: <lukumäärä>
  ```
  Otsikkorivi, sitten jokaiselle esiintyvälle tyypille rivi kahden välilyönnin sisennyksellä,
  tyyppien id:t aakkos- (Unicode-koodipiste-) järjestyksessä, jokainen rivi päättyy rivinvaihtoon.
  Säiliöt lasketaan myös omana tyyppinään.

Uuden toiminnon lisääminen tarkoittaa uuden `kind`-arvon määrittelyä tähän dokumenttiin ja
toteutuksiin.

### 4.6 Olion oma kuvake (`<icon-field name="…"/>`)
Tyyppi voi nimetä **kuvakekentän**: jos olion kentän `name` arvo (trimmattuna) ei ole tyhjä, se on olion oma kuvake, ja se korvaa tyypin
`icon`-kuvakkeen. Kenttä lisätään tyypin oletuskentäksi (tyhjänä) ja kuuluu tyypin määrittelyyn, joten sitä ei voi nimetä uudelleen
(2.5.1). Tyypillä voi olla enintään yksi kuvakekenttä.
- **Arvo:** kuvatiedoston nimi tai polku. Pelkkä nimi (ei polkuerotinta) haetaan ensin `spec/icons/`-kansiosta; jollei sitä löydy tai arvo on polku, tiedosto luetaan
  tiedostojärjestelmästä (suhteellinen polku työpöytätiedoston kansiosta lähtien). Arvo tallennetaan kuten muutkin kentät (luku 5), ja
  kopio perii sen.
- **Käyttöliittymä:** tiedosto pitää voida lukea kuvana (PNG, JPEG, GIF tai BMP, enintään 512 kt ja 1024 × 1024 pikseliä). Muuten
  (tiedostoa ei ole, se on virheellinen tai liian suuri) olio näyttää tyypin kuvakkeen eikä käyttäjää keskeytetä. Kentän muutos
  päivittää kuvakkeen heti; tyhjä kenttä palauttaa tyypin kuvakkeen.
- **Kuvan pudotus tiedostonhallinnasta:** kuvatiedoston voi raahata toisesta ohjelmasta kuvakekenttätyypin ikonille. Käyttöliittymä kopioi
  ensimmäisen kelvollisen kuvan työpöytätiedoston kansion alikansioon `images/` (samanniminen samansisältöinen tiedosto käytetään
  uudelleen, erisisältöinen saa nimeen `-2`, `-3`…), asettaa kenttään suhteellisen polun (`images/nimi.png`) ja päivittää kuvakkeen kuten
  kentän muutoksessa. Jos mikään pudotetuista tiedostoista ei kelpaa kuvaksi, näytetään ilmoitus eikä mitään muuteta. Tyypit ilman
  kuvakekenttää eivät ota pudotusta vastaan.
- **Yhteensopivuus:** vain nimen normalisointi (trimmaus, tyhjä = ei kuvaketta) on yhteensopivuustestattava (`<item-icon>`, luku 6);
  tiedoston haku ja piirto ovat käyttöliittymän asia.

### 4.7 Aiemmat nimet (`formerly`)
Elementeillä `<type>`, `<field>` ja `<icon-field>` voi olla attribuutti `formerly`: tunniste tai nimi, joka sillä oli
`types.xml`-tiedoston aiemmassa versiossa (PKDesktopin tyypit nimettiin ensin suomeksi, esim. `henkilö` → `person`,
`Määrä` → `Quantity`). Tallennettua työpöytää ladattaessa olio, jonka `type` on jonkin tyypin `formerly`, saa sen
tyypin, ja kenttä, jonka `key` on olion tyypin jonkin kentän `formerly`, luetaan nykyisellä nimellä (ellei oliolla ole
myös nykyisen niminen kenttä). Käyttäjän vapaat kentät säilyttävät nimensä. Seuraava tallennus kirjoittaa vain
nykyiset nimet.

## 5. Tallennusmuoto

```xml
<desktop>
  <item type="person" name="Petri" x="12" y="34">    <!-- x ja y vain, jos oma paikka -->
    <prop key="Phone" value=""/>                     <!-- kentät järjestyksessä -->
    <item …/>                                        <!-- säiliön lapset sisäkkäin -->
  </item>
</desktop>
```

- Tiedoston juuri vastaa työpöytäsäiliötä; sen lapset ovat `<item>`-elementtejä.
- Lataus korvaa tyypin oletuskentät tiedoston kentillä (tiedosto on totuus).
- **Tuntematon tyyppi**: olio ladataan silti (tyyppi ilman ikonia, ilman sääntöjä; säiliönä, jos sillä on
  lapsia) ja tallennetaan takaisin muuttumattomana, jotta tieto ei katoa.
- Jokaisella käyttäjällä on oma työpöytätiedostonsa (luku 5.1).
- XML:n jäsennyksessä DOCTYPE-määritykset kielletään (turvallisuus).

### 5.1 Käyttäjät
Käyttäjät tallennetaan käyttäjän kotihakemiston kansioon `.pkdesktop/`:
```
.pkdesktop/users.xml                 käyttäjätiedot
.pkdesktop/users/<tunnus>/desktop.xml   kyseisen käyttäjän työpöytä (luku 5)
```
```xml
<users last="Petri">      <!-- last = viimeksi kirjautunut, kirjautumisen esitäyttö -->
  <user name="Petri" salt="base64" iterations="600000" hash="base64"/>
</users>
```
- **Salasanaa ei tallenneta.** Tiiviste = PBKDF2-HMAC-SHA256, 256 bittiä, salasana UTF-8-koodattuna,
  16 tavun satunnainen suola, iteraatioita 600 000 uusille tunnuksille (tallennettu määrä pätee
  tarkistettaessa). Vertailu vakioaikaisesti. Suola ja tiiviste base64:nä.
- **Tunnus**: 1–32 merkkiä, lauseke `[\p{L}\p{N}_-][\p{L}\p{N}_.-]{0,31}` (ei pisteellä alkavaa, ei
  polkumerkkejä). Tunnus on yksilöllinen **kirjainkoosta riippumatta**; tallennetaan sellaisena kuin se
  luotiin ja kirjautuminen palauttaa tallennetun muodon.
- **Salasana**: vähintään 6 merkkiä, uudelleensyöttö täsmää (luonnissa).
- `users.xml` kirjoitetaan väliaikaistiedoston kautta, ja järjestelmissä joissa se on mahdollista vain
  omistajalla on lukuoikeus (`rw-------`).
- Ennen käyttäjiä tallennettu yhteinen `.pkdesktop/desktop.xml` otetaan käyttöön ainoalle käyttäjälle,
  jolla ei vielä ole omaa tiedostoa (siirtymä vanhasta).
- **Rajaus**: tämä erottaa käyttäjät ohjelmassa, mutta ei suojaa tiedostoja käyttöjärjestelmän
  tasolla (saman käyttöjärjestelmätunnuksen alla ne ovat luettavissa).

## 6. Yhteensopivuustestit (`conformance.xml`)

Toteutuksen on läpäistävä kaikki tapaukset (tyypit luetaan `types.xml`-tiedostosta):

| Elementti | Tarkistus |
|---|---|
| `<parse input expect>` | luvun jäsennys (4.1); `expect` = luku tai `invalid` |
| `<format value as expect>` | muotoilu (4.3); `as` = `number` tai `money` |
| `<password-hash password salt iterations expect>` | PBKDF2-tiiviste (5.1), tulos base64:nä |
| `<valid-username input expect>` | tunnuksen kelpoisuus (5.1), `expect` = `true`/`false` |
| `<summary-case container-type>` | luo säiliön ja siihen `<item>`-lapset (muoto kuten luku 5), laske yhteenveto, vertaa `<expect>`-tekstiin |
| `<field-valid type field value expect>` | luo `type`-tyyppisen olion ja tarkistaa kentän `field` arvon `value` sen lajin mukaan (2.5.2); `expect` = `true`/`false`; `<field-kind type field expect>` tarkistaa kentän lajin |
| `<item-icon type value expect>` | luo `type`-tyyppisen olion ja asettaa kentän `Image` arvoksi `value`; olion oma kuvake (4.6) on `expect` (tyhjä, jos tyypillä ei ole kuvakekenttää tai arvo on tyhjä) |
| `<report-case>` | luo työpöydän, suorita `count-report`-toiminnon teksti, vertaa `<expect>`-tekstiin |
| `<item-name input expect>` | olion nimen normalisointi (2.5.1): trimmattu nimi tai `invalid` |
| `<field-name input expect>` | kentän nimen normalisointi (2.5.1): trimmattu nimi tai `invalid` |
| `<field-rename type extra from to expect order?>` | luo `type`-tyyppisen olion ja lisää sille vapaat kentät `extra` (pilkuilla eroteltu), nimeä kenttä `from` nimelle `to`; `expect` = `ok`, `unchanged`, `invalid`, `missing`, `reserved` tai `exists`; `order` = kenttien järjestys onnistuneen muutoksen jälkeen |

Vertailu on tarkka merkkijonovertailu.

## 7. Siirtäminen toiselle kielelle – tarkistuslista

1. Lue `types.xml` → tyyppirekisteri (4). Virheistä ilmoitus.
2. Toteuta tietomalli (3), luvun jäsennys ja desimaaliaritmetiikka (4.1), muotoilu ja yhteenveto (4.3).
3. Toteuta tallennus ja lataus (5) ja varmista, että tuntematon tyyppi säilyy.
4. Toteuta paneeli, ikonit ja asettelu (2.1–2.2).
5. Toteuta raahaus, pudotus ja koukut (2.3, 4.4), valikot (2.4), lomake (2.5).
5b. Toteuta käynnistys, kirjautuminen ja käyttäjät (2.7, 5.1) sekä työpöytäympäristö (2.8).
6. Aja `conformance.xml`-tapaukset; vertaa lopuksi omaa tallennustiedostoasi Java-version tuottamaan
   (`demo.xml`:stä käynnistetty ja tallennettu tiedosto on sisällöltään sama).

## 8. Java-toteutuksen kartta

Vertailutoteutus koostuu UI-riippumattomasta **moottorista** (Java), joka toteuttaa tämän määrittelyn säännöt, ja
**Qonduit**-isännästä (C++/Qt), joka piirtää käyttöliittymän (luvut 2.1–2.8). Niiden välinen protokolla on
`../../protocol.md`. Aiempi Java/Swing-käyttöliittymä on poistettu.

| Käsite | Toteutus |
|---|---|
| tyyppirekisteri, `types.xml` | `src/pkdesktop/ItemType`, `TypeLoader` |
| tietomalli | `DesktopItem`, `DesktopContainer` |
| luvut, yhteenveto | `Numbers`, `SummarySpec` |
| pudotuskysymykset (tieto ja tarkistus) | `DropPrompts` |
| toiminnot | `Actions` |
| tallennus (luku 5) | `DesktopStorage` |
| käyttäjät, salasanat (5.1) | `UserStore` |
| tiedostojen haku (`spec/`) | `SpecFiles` |
| speksimoottori isännän päällä: pudotukset, kysymykset, yhteenvedot, lomake, kirjautuminen, käyttäjäkohtaiset työpöydät | `src/pkdesktop/app/PKDesktopModule`, `DropRunner` |
| käynnistys (isäntä + moduuli) | `src/pkdesktop/PKDesktop` |
| kirjautumis- ja tervetuloruutu (2.7): sisältö ja tekstit | `src/pkdesktop/app/LoginUi`, `spec/screens.xml` |
| täysruudun näkymien piirto, käynnistyslogo, työpöytäympäristö (2.8), ikonit, ikkunat, raahaus (2.1–2.4) | `host/` (C++/Qt) |
| moduulirajapinta Javalle | `../../java/src/qonduit/client/` |
| testit | `test/pkdesktop/ConformanceTest`, `UserStoreTest`; `tests/` (PKDesktop Qonduitin päällä); `../../host/tests/` (isäntä) |
