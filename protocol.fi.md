# Qonduit – isäntä–moduuli-protokolla (versio 2.14)

*In English: [protocol.md](protocol.md). Englanninkielinen versio on ensisijainen; tätä käännöstä ei välttämättä päivitetä.*

Qonduit on "tyhmä" työpöytäisäntä (C++/Qt, hakemisto `host/`): se piirtää työpöydän, tehtäväpalkin ja
ikkunat, mutta ei tunne mitään liiketoimintalogiikkaa. **Moduulit** ovat erillisiä prosesseja (esim. Java),
jotka kertovat isännälle, mitä ikkunoita ja komponentteja näytetään, ja saavat takaisin käyttäjän tapahtumat.
Moduulin voi kirjoittaa millä kielellä tahansa, joka osaa Unix-socketin ja JSONin.

Tämä dokumentti on protokollan ainoa lähde: sekä isäntä että moduulikirjastot toteuttavat sen
(Java: `java/src/qonduit/client/`, Python: `python/qonduit/`).

## 1. Yhteys

- **Unix domain socket**: `$XDG_RUNTIME_DIR/qonduit/qonduit.sock` (kansion oikeudet 0700). Isäntä asettaa
  ympäristömuuttujan `QONDUIT_SOCKET` käynnistämilleen moduuleille; moduuli käyttää sitä, jos se on asetettu.
- Vain kansion omistaja pääsee socketiin. Protokolla ei tee muuta tunnistautumista.
- **Kehystys**: jokainen viesti on yksi JSON-objekti **yhdellä rivillä** (UTF-8, päättyy `\n`).
  Rivin enimmäispituus on 16 MiB; pidempi rivi katkaisee yhteyden.
- Moduuli → isäntä viesteissä on kenttä `"action"`. Isäntä → moduuli viesteissä on kenttä `"event"`.
- Tuntemattomat kentät jätetään huomiotta (jatkossa lisättävät kentät eivät riko vanhoja moduuleja).
- Jokaisessa moduulin viestissä saa olla valinnainen `"request_id"` (merkkijono); isäntä toistaa sen
  mahdollisessa `error`-vastauksessa.

## 2. Kättely

Ensimmäinen viesti **on** `hello`. Muut viestit ennen sitä hylätään (`error` ja yhteys katkaistaan).

```json
{"action":"hello","protocol_version":"1.0","app":"varasto","title":"Varasto"}
```

Isäntä vastaa:

```json
{"event":"welcome","protocol_version":"2.14","client_id":1,
 "host":{"name":"qonduit","version":"0.1"},"cache_dir":"/run/user/1000/qonduit/cache"}
```

- Pääversion (ennen pistettä) pitää täsmätä, muuten `error` (`code":"version"`) ja yhteys katkeaa.
  Pienempi versio saa poiketa: vanhempi moduuli toimii uudemman isännän kanssa.
  Versio 1.1 lisäsi oliotyöpöydän (luku 7) ja `prompt`-komennon, versio 1.2 kirjautumisen (luku 8) ja versio 1.3 teeman ja tekstit (luku 9) ja versio 1.4 valikot (luku 10); ne ovat
  valinnaisia, joten vanhemmat moduulit toimivat ennallaan. Versio 2.0 korvasi isännän kirjautumisruudun (luku 8, 1.2)
  täysruudun näkymillä (`create_screen`): se on yhteensopimaton muutos, joten pääversio on 2. Versio 2.1 lisäsi X11-ikkunanhallinnan 2.2 sen tapahtumat, komennot ja säännöt moduulille sekä 2.3 pikanäppäimet ja työtilat (luku 12). Versio 2.4 lisäsi usean olion valinnan (luku 7.8): `item_drop` ja `item_delete_request` saivat kentän `items`. Versio 2.5 lisäsi olion uudelleennimeämisen (luku 7.9) ja 2.6 moduulin omat kuvakkeet (luku 7.10) sekä 2.7 tiedostojen pudotuksen tiedostonhallinnasta (luku 7.11) ja 2.8 QML-komponentin (luku 13) sekä 2.9 ikkunan `center`-valinnan ja 2.10 tehtäväpalkin ja Käynnistä-valikon QML:n (luku 13.6; sammutusvahvistus mukana) sekä 2.11 kuvakeviitteet, ikonin vihjeen, `container_open`in, työpöydän taustalle pudotetut tiedostot ja tiedostojen leikepöydän (luku 7.14) sekä 2.12 usean näytön erilliset työpöydät (luku 7.15) ja 2.13 tehtäväpalkin ikkunavalikon (luku 14) sekä 2.14 ikkunan valikon otsikkopalkkiin, käskyt *pidä päällimmäisenä*, *kaikissa työtiloissa*, *pakota sulkeminen*, `move_by` ja `resize_by` ja tehtäväpalkin QML:n tuntemattomien tapahtumien välityksen moduulille (`shell_qml_event`, luku 13.6).
- `cache_dir` on kansio, jonne moduuli kirjoittaa suuret taulukkotiedostot (luku 5).

## 3. Ikkunat ja komponentit

### 3.1 `create_window`

```json
{"action":"create_window","window_id":"win1","title":"Varasto – tuotehaku",
 "width":800,"height":600,"layout":"vbox",
 "components":[
   {"type":"label","id":"lbl","text":"Syötä tuotekoodi tai nimi:"},
   {"type":"text_input","id":"q","placeholder":"Esim. 100234..."},
   {"type":"button","id":"go","text":"Hae tuotteet"},
   {"type":"table_view","id":"tbl","stretch":1,
    "data_source":{"type":"inline","columns":["Koodi","Nimi"],"rows":[["1","Ruuvi"]]}}
 ]}
```

- `window_id`: moduulin oma tunniste (1–128 merkkiä), yksilöllinen moduulin sisällä. Samalla tunnisteella
  uutta ikkunaa ei voi luoda ennen kuin edellinen on suljettu (`error`, `code":"duplicate_window"`).
- `width`, `height` pikseleinä (oletus 640 × 480, rajat 100–16384).
- `layout`: `vbox` (oletus) tai `hbox`; `components` on lista komponentteja.
- Virheellinen määrittely hylätään kokonaan (`error`, `code":"bad_window"`), ikkunaa ei luoda osittain.

`center` (valinnainen, totuusarvo): ikkuna avautuu työpöytäalueen keskelle porrastuksen sijaan (versio 2.9; esim. valintaikkunat). `debug_state` kertoo ikkunoiden paikan ja koon
(`x`, `y`, `width`, `height`).

### 3.2 Komponentit

Yhteiset kentät: `type` (pakollinen), `id` (pakollinen vuorovaikutteisille komponenteille, yksilöllinen
ikkunassa), `enabled` (oletus tosi), `visible` (oletus tosi), `tooltip`, `stretch` (kokonaisluku, oletus 0),
`style` (nimetty tyyli, ulkoasu tulee teemasta, ks. 8.3), `width`, `height`, `min_height` (px), `align` (`left`/`center`/`right` säiliössä),
`text_align` (labelin ja kellon teksti), `autofocus` (tosi: kohdistus tähän, kun ikkuna tai näkymä avautuu); säiliöillä lisäksi
`margins` (`[vasen, ylä, oikea, ala]`) ja `spacing`.

| `type` | Kentät | Syöttö `form_state`ssa |
|---|---|---|
| `label` | `text` | – |
| `text_input` | `text`, `placeholder`, `password`, `read_only`, `notify_changes` | merkkijono |
| `text_area` | `text`, `placeholder`, `read_only`, `notify_changes` | merkkijono |
| `button` | `text`, `default` | – |
| `checkbox` | `text`, `checked` | totuusarvo |
| `combo_box` | `items` (lista merkkijonoja), `selected` (indeksi tai teksti) | valittu teksti |
| `table_view` | `data_source` (luku 5) | – |
| `vbox`, `hbox` | `components`, `spacing` | – (lapset mukaan) |
| `group` | `title`, `layout` (`vbox`/`hbox`), `components` | – (lapset mukaan) |
| `qml` | `id` (pakollinen), `source` (QML-teksti, pakollinen), `data`? (alkuarvot, objekti), `background`? (väri), `stretch` (oletus 1) | – (ei mukana `form_state`ssa; tapahtumat `qml_event`, luku 13) |
| `spacer` | `stretch` (oletus 1), `size` (kiinteä koko px; silloin ei venytä) | – |
| `clock` | `format` (Qt:n muotoilu, esim. `HH:mm`), `id`? | – (päivittyy itse, kieli `locale`-tekstistä) |
| `image` | `file` (nimi spec-kansiosta tai välimuistikansion `images/`-kansiosta), `width`, `height` (px tai `"20%"` ruudusta) | – |

Rajat: enintään 16 sisäkkäisyystasoa ja 5 000 komponenttia ikkunaa kohden.

### 3.3 Muut komennot

| `action` | Kentät | Vaikutus |
|---|---|---|
| `close_window` | `window_id` | sulkee ikkunan (ei `window_closed`-tapahtumaa, moduuli sulki itse) |
| `set_title` | `window_id`, `title` | vaihtaa otsikon |
| `set_property` | `window_id`, `target_id`, `property`, `value` | muuttaa komponentin ominaisuutta (alla) |
| `set_table` | `window_id`, `target_id`, `data_source` | vaihtaa taulukon sisällön |
| `refresh_table` | `window_id`, `target_id` | ajaa SQLite-kyselyn uudelleen (sisältö päivittyy) |
| `message_box` | `message_id`, `title`, `text`, `kind`, `buttons` | näyttää viestiruudun (3.5) |

**`set_property`** – tuetut ominaisuudet:

| `property` | Komponentit | Arvo |
|---|---|---|
| `text` | label, button, checkbox, text_input, text_area | merkkijono |
| `placeholder` | text_input, text_area | merkkijono |
| `checked` | checkbox | totuusarvo |
| `items` | combo_box | lista merkkijonoja (korvaa) |
| `selected` | combo_box | indeksi tai teksti |
| `enabled`, `visible` | kaikki | totuusarvo |
| `tooltip` | kaikki | merkkijono |
| `focus` | kaikki kohdistettavat | `true` siirtää kohdistuksen |

Tuntematon ikkuna, komponentti tai ominaisuus → `error` (`code":"not_found"` / `"bad_property"`).

### 3.4 Tapahtumat (isäntä → moduuli)

Käyttäjän toiminta tulee yhtenä tapahtumatyyppinä `user_action`:

```json
{"event":"user_action","action_type":"button_click","window_id":"win1","target_id":"go",
 "form_state":{"q":"Ruuvimeisseli"}}
```

`form_state` sisältää **kaikkien** ikkunan syöttökomponenttien (text_input, text_area, checkbox, combo_box)
nykyiset arvot avaimenaan `id`.

| `action_type` | Milloin | Lisäkentät |
|---|---|---|
| `button_click` | painiketta painettu | – |
| `text_submitted` | Enter text_input-kentässä | `value` |
| `text_changed` | teksti muuttui (vain jos `notify_changes` on tosi) | `value` |
| `checkbox_toggled` | valintaruutu vaihtui | `value` (totuusarvo) |
| `selection_changed` | combo_box-valinta vaihtui | `value` (teksti), `index` |
| `table_row_activated` | taulukon rivi kaksoisklikattu tai Enter | `row` (objekti: sarake → arvo), `row_index` |
| `table_selection_changed` | taulukon valinta vaihtui | `row`, `row_index` |

Muut tapahtumat:

| `event` | Kentät | Milloin |
|---|---|---|
| `window_closed` | `window_id`, `reason` (`user`) | käyttäjä sulki ikkunan |
| `message_box_result` | `message_id`, `button` | viestiruutu vastattu (3.5) |
| `error` | `code`, `message`, `request_id`?, `window_id`?, `target_id`? | komento hylättiin |
| `shutdown` | – | isäntä sulkeutuu; moduulin pitäisi päättyä |

### 3.5 Viestiruutu

```json
{"action":"message_box","message_id":"m1","title":"Poista","text":"Poistetaanko rivi?",
 "kind":"question","buttons":["yes","no"]}
```
`kind`: `info`, `question`, `warning`, `error`. `buttons`: lista arvoista `ok`, `cancel`, `yes`, `no`
(oletus `["ok"]`). Vastaus: `{"event":"message_box_result","message_id":"m1","button":"yes"}`.
Ruudun sulkeminen ilman valintaa antaa `cancel` (tai `no`/`ok`, jos `cancel` ei ole tarjolla).
Viestiruutu ei estä muuta toimintaa (ei modaalinen koko isännälle).

## 4. Moduulin elinkaari ja eristys

- Kun yhteys katkeaa (moduuli päättyy tai kaatuu), isäntä **sulkee kaikki moduulin ikkunat ja viestiruudut**
  ja ilmoittaa asiasta tehtäväpalkissa. Muut moduulit ja työpöytä jatkavat normaalisti.
- Käyttäjä voi sulkea ikkunan; moduuli saa `window_closed`. Moduuli päättää itse, mitä sen jälkeen tapahtuu.
- Isäntä voi käynnistää moduuleja Käynnistä-valikosta (luku 6). Moduuli voi myös olla käynnistetty muualta.

## 5. Taulukon datalähde

`data_source` on joko **inline** (pienet taulukot) tai **sqlite** (suuret taulukot, ei kulje socketin kautta).

```json
{"type":"inline","columns":["Koodi","Nimi"],"rows":[["1","Ruuvi"],["2","Naula"]]}
```

```json
{"type":"sqlite","file":"inv101.sqlite","query":"SELECT code, name, stock_qty FROM search_results"}
```

- **sqlite**: moduuli kirjoittaa SQLite-tiedoston `cache_dir`-kansioon ja kertoo vain tiedoston nimen
  ja kyselyn. Isäntä avaa tiedoston **vain luku -tilassa** ja lukee rivit laiskasti, joten myös satojatuhansia rivejä
  voi näyttää heti.
- **Turvarajat (isäntä pakottaa):**
  - `file` on joko pelkkä tiedostonimi tai polku, joka **sijaitsee `cache_dir`-kansiossa**; muu polku
    hylätään (`error`, `code":"forbidden_path"`).
  - `query` on yksi `SELECT`-lause (ei useita lauseita); muu hylätään (`error`, `code":"forbidden_query"`).
- Isäntä pitää taulukon kyselyn auki, ja SQLiten oletustilassa (rollback-journal) se **estää kirjoittajaa**
  (`database is locked`). Kaksi toimivaa tapaa päivittää dataa:
  1. kirjoita uusi tiedosto uudella nimellä ja vaihda se `set_table`illa (suositus), tai
  2. käytä SQLiten **WAL-tilaa** (`PRAGMA journal_mode=WAL`) ja kutsu muutosten jälkeen `refresh_table`.
- Kyselyn sarakeotsikot ovat taulukon otsikot.

## 6. Moduulien käynnistys (isäntä)

Isäntä lukee moduulimääritykset tiedostoista `~/.config/qonduit/modules/*.json`:

```json
{"name":"Varasto","command":["java","-jar","/polku/varasto.jar"],"cwd":"/polku"}
```

Ne näkyvät Käynnistä-valikossa. Valinta käynnistää komennon erillisenä prosessina ja asettaa sille
`QONDUIT_SOCKET`-ympäristömuuttujan. `cwd` on valinnainen.

## 7. Oliotyöpöytä (versio 1.1)

Isäntä sisältää **oliotyöpöydän** osana itseään: työpöydällä on ikoneita (oliot), **säiliöt** avautuvat
kansion tavoin ali-ikkunoiksi, ja ikoneja raahataan säiliöstä toiseen. Isäntä hoitaa piirtämisen,
raahauksen ja ikkunat; **moduuli omistaa tiedot ja päättää säännöistä** (mitä pudotukselle tapahtuu).
Tämä on sama idea kuin `SPEC.md`: oliot, säiliöt, tyypit, siirto ja Ctrl-kopio.

### 7.1 Käsitteet

- **Tyyppi** (`define_type`): olion laji (henkilö, tuote, tilaus...). Kertoo ikonin, onko olio säiliö ja
  mitä tyyppejä säiliö hyväksyy. Tyypit ovat moduulikohtaisia.
- **Olio** (`item_add`): `item_id` on moduulin oma tunniste (1–128 merkkiä, yksilöllinen moduulin sisällä).
- **Juuri**: työpöytä itse on säiliö, jonka `parent_id` on `"desktop"` (oletus). Se hyväksyy kaiken. Useampi
  moduuli voi lisätä olioita työpöydälle; säiliö voi sisältää vain saman moduulin olioita.
- Olion paikka säiliössä on joko **oma** (`x`,`y` pikseleinä säiliön ikkunassa) tai ei (silloin asettelu on
  automaattinen: vasemmalta oikealle, rivi vaihtuu ikkunan leveyden mukaan).

### 7.2 Komennot (moduuli → isäntä)

| `action` | Kentät | Vaikutus |
|---|---|---|
| `define_type` | `type`, `label`?, `icon`?, `container`?, `accepts`?, `creatable`? | määrittelee tyypin (alla) |
| `item_add` | `item_id`, `type`, `name`, `parent_id`?, `x`?, `y`?, `icon`? | lisää olion (`icon`: olion oma kuvake, 7.10) |
| `item_remove` | `item_id` | poistaa olion ja sen sisällön; avoimet säiliöikkunat sulkeutuvat |
| `item_move` | `item_id`, `parent_id`?, `x`?, `y`? | siirtää olion (toiseen säiliöön ja/tai paikkaan) |
| `item_arrange` | `ids`, `parent_id`?, `auto`? | järjestää säiliön (oletus työpöytä) oman moduulin oliot: annetut tunnukset siirtyvät annettuun järjestykseen (loput jäävät niiden edelle); `auto` poistaa kaikilta oman moduulin olioilta kiinteät paikat, jolloin ikonit asettuvat riveihin (7.13) |
| `item_update` | `item_id`, `name`?, `status`?, `icon`? | vaihtaa nimen, säiliön ikkunan alareunan tilarivin tekstin tai olion oman kuvakkeen (7.10; tyhjä = tyypin kuvake) |
| `define_icon` | `icon`, `data` | lähettää moduulin oman kuvakkeen (7.10) |
| `drop_result` | `drop_id`, `accepted` | vastaus pudotukseen (7.4) |
| `prompt` | `prompt_id`, `title`, `text`, `default`? | kysyy käyttäjältä tekstin (7.5) |

**`define_type`**: `icon` on kuvakkeen nimi: ensin haetaan moduulin itse lähettämä kuva (`define_icon`, 7.10), sitten tiedosto isännän
`spec/icons/`-kansiosta tai `cache_dir/icons/`-kansiosta (vain nimi, ei polkua); puuttuva kuva korvataan paikkamerkillä. Yksivärinen tumma kuvake vaalennetaan
automaattisesti tummalla työpöydällä. `container` (oletus epätosi) tekee tyypistä säiliön; `accepts` on
lista tyyppejä, joita säiliö hyväksyy (tyhjä tai puuttuva = kaikki); `creatable` (oletus epätosi) tuo tyypin
valikkoon *Uusi `<label>`…* (7.6). `accepts_files` (oletus epätosi) sallii tiedostojen pudotuksen tämän tyypin ikoneille (7.11).

**Virheet** (`error`): `duplicate_item`, `not_found` (olio tai vanhempi), `bad_type` (tuntematon tyyppi),
`not_container` (vanhempi ei ole säiliö), `bad_item` (virheellinen kenttä), `forbidden` (siirto säiliön
sisään itseensä).

### 7.3 Käyttäjän toiminta (isäntä → moduuli)

| `event` | Kentät | Milloin |
|---|---|---|
| `item_open` | `item_id` | kaksoisklikkaus, Enter tai valikon *Avaa* **ei-säiliölle** (säiliö avautuu isännän omaksi ikkunaksi) |
| `item_drop` | `drop_id`, `item_id`, `target_id`, `x`, `y`, `copy` | ikoni pudotettu säiliöön (7.4) |
| `item_delete_request` | `item_id` | valikko *Poista…* tai Delete-näppäin |
| `item_create_request` | `parent_id`, `type`, `name`, `x`, `y` | valikko *Uusi `<tyyppi>`…* ja nimi annettu |
| `prompt_result` | `prompt_id`, `value` | kysymykseen vastattu (`null`, jos peruttiin) |

Isäntä **ei muuta tietoja itse**: pudotus, poisto ja luonti ovat pyyntöjä, joihin moduuli vastaa
komennoilla (`item_move`, `item_add`, `item_remove`).

### 7.4 Raahaus ja pudotus

- Raahaus alkaa, kun hiiri on liikkunut vähintään 4 px painalluksesta; ikoni seuraa hiirtä kaikkien ikkunoiden
  päällä. Kohdepaneeli (työpöytä tai säiliöikkuna) korostuu **vihreänä**, jos se hyväksyy tyypin, muuten
  **punaisena**.
- **Paikalliset säännöt** (isäntä pakottaa ilman moduulia): kohde hyväksyy tyypin (`accepts`), kohde on
  saman moduulin, eikä säiliötä viedä itsensä tai oman sisältönsä sisään. Muuten ikoni palaa paikalleen eikä
  moduuli saa mitään.
- Muuten isäntä lähettää `item_drop`-tapahtuman. `target_id` on kohdesäiliön tunniste tai `"desktop"`; `x`,`y`
  on pudotuspaikka kohteen koordinaateissa; `copy` on tosi, jos Ctrl oli pohjassa vapautushetkellä.
  Siirto saman paneelin sisällä (vain paikka muuttuu) on myös `item_drop`.
- Moduulin on vastattava **täsmälleen kerran** komennolla `drop_result` (`accepted`: tosi/epätosi). Jos
  hyväksyy, sen on lähetettävä tilanmuutokset (`item_move` siirrolle, `item_add` uudelle kopiolle) **ennen**
  `drop_result`ia. Hylkäys jättää kaiken ennalleen (ikoni on koko ajan alkuperäisellä paikallaan). Jos vastausta
  ei tule 10 sekunnissa, isäntä pitää pudotusta hylättynä ja ilmoittaa asiasta tehtäväpalkissa.

### 7.8 Usean olion valinta (versio 2.4)

Paneelissa (työpöytä tai säiliön ikkuna) voi valita useita ikoneita: Ctrl- tai Shift-klikkaus lisää tai poistaa valinnasta, raahaus tyhjästä
kohdasta piirtää valintakehyksen (Ctrl/Shift lisää aiempaan valintaan), Ctrl+A valitsee kaikki ja Esc poistaa valinnan. Valitun ikonin
raahaaminen raahaa koko valinnan (haamussa on lukumäärä), ja Delete tai valikon *Poista…* koskee koko valintaa. Valinta on isännän
tila eikä siitä lähde tapahtumia; moduuli saa vain valintaan perustuvat pyynnöt:

- `item_drop` sisältää nyt aina kentän `items`: lista `{"item_id", "x", "y"}` kaikista pudotettavista olioista (ensimmäinen on raahattu
  olio, jonka tiedot ovat myös kentissä `item_id`, `x` ja `y`). Ikonien keskinäinen asettelu säilyy: jokaisen paikka on raahatun
  olion paikka + oliot erottava siirtymä (ei negatiivinen). Pudotus on kokonaisuus: moduulin vastaa yhdellä `drop_result`illa ja
  hyväksyy tai hylkää kaikki. Isäntä lähettää pudotuksen vain, jos kohde hyväksyy **kaikki** oliot; muuten se hylkää sen itse. Eri
  moduulien omistamista olioista lähtee yksi `item_drop` omistajaa kohden. Vanha moduuli, joka lukee vain `item_id`:n, siirtää
  vain raahatun olion.
- `item_delete_request` sisältää kentän `items` (poistettavien olioiden tunnukset, ensimmäinen myös `item_id`:ssä); omistajaa
  kohden yksi pyyntö, jotta moduuli voi kysyä varmistuksen kerran.

**Pitkä painallus** (kosketusnäyttö): kun hiiren vasenta painiketta (tai sormea) pidetään ikonilla tai paneelin tyhjässä kohdassa
`long_press` millisekuntia (teema, luku 9; oletus 800, 0 = pois) liikuttamatta sitä, avautuu sama valikko kuin oikealla painikkeella (ikonin
valikko, tai tyhjän kohdan valikko). Liike yli raahauskynnyksen tai painikkeen vapautus ennen aikarajaa peruu sen, joten raahaus ja
valintakehys toimivat ennallaan. Pitkä painallus valitsee ikonin kuten oikea painike (valittuun ikoniin se ei kajoa).

Testikomennot (`--allow-debug`, `container_id` = `desktop` tai avoimen säiliön tunnus): `debug_select` (`item_ids`, `additive`?),
`debug_select_rect` (`x`, `y`, `width`, `height`, `additive`?), `debug_pane_key` (`key`: `ctrl+a`, `escape`, `delete`, `return`),
`debug_selection` (vastaus `debug_selection`: `selected`), `debug_mouse` (`container_id`, `item_id`?, `type`: `press`/`move`/`release`, `x`, `y`: hiiritapahtuma ikonille tai paneelille), `debug_popup` (vastaus `debug_popup`: `open`, `items`; `close`: sulkee valikon), `debug_drop_selection` (`item_id`, `target_id`, `x`, `y`, `copy`: kuin käyttäjä
raahaisi valinnan) sekä `debug_drop` kentällä `items` usean olion pudotukseen.

### 7.9 Olion uudelleennimeäminen (versio 2.5)

Käyttäjä voi nimetä olion uudelleen ikonin valikon kohdalla *Nimeä uudelleen…* (tunniste `rename`; kuuluu oletusvalikkoon, ja
`define_type`n `menu` voi sisältää sen) tai F2:lla (yksi valittu ikoni). Isäntä avaa muokkauskentän ikonin nimen päälle: Enter ja
kohdistuksen poistuminen vahvistavat, Esc peruu. Isäntä **ei vaihda nimeä itse**: se lähettää omistajamoduulille tapahtuman

| `event` | Kentät | Milloin |
|---|---|---|
| `item_rename_request` | `item_id`, `name` | käyttäjä vahvisti uuden nimen (trimmattuna; tyhjä tai muuttumaton nimi ei lähde) |

ja nimi vaihtuu vasta, kun moduuli vahvistaa sen `item_update`lla (`name`). Moduuli päättää, hyväksytäänkö nimi (esim. tarkistus,
`SPEC.md` 2.5.1); hylätessään se ei tee mitään. Testikomennot: `debug_rename` (`item_id`, `name`: lähettää pyynnön suoraan), `debug_rename_edit`
(`item_id`, `text`, `finish`: `enter`/`escape`/`blur`: avaa muokkauskentän, kirjoittaa tekstin ja päättää sen) ja `debug_scene`-vastauksen kenttä
`rename_editors` (ikonit, joiden nimeä muokataan); `debug_pane_key` ymmärtää myös näppäimen `f2`.

### 7.10 Moduulin omat kuvakkeet (versio 2.6)

Moduuli voi lähettää kuvakkeensa suoraan protokollassa, joten isännän ei tarvitse löytää niitä levyltä (myös kuvakkeita, jotka syntyvät
ajon aikana, kuten tuotekuvat). `define_icon` (`icon`, `data`) rekisteröi kuvan: `icon` on tunniste (Unicode-kirjaimet ja -numerot, piste,
alaviiva, viiva; 1–64 merkkiä, ei polkua eikä pistettä alussa) ja `data` kuva base64-koodattuna. Tunnistetta käytetään kuvakkeena
kahdessa paikassa: tyypin `icon` (`define_type`) ja **olion** oma `icon` (`item_add` ja `item_update`; tyhjä merkkijono palauttaa tyypin
kuvakkeen). Olion kuvake voittaa tyypin kuvakkeen.

- **Kuvan vaatimukset:** PNG, JPEG, GIF tai BMP (ei SVG), enintään 512 kt, enintään 1024×1024 px; kuva skaalataan ikonin kokoon
  (`icon_size`, luku 9) kuvasuhde säilyttäen. Yksivärinen tumma symboli vaalennetaan tummalla työpöydällä kuten tiedostokuvakkeet; värillistä
  kuvaa ei muuteta. Moduulia kohden enintään 500 kuvaketta ja yhteensä 16 Mt purettuna. Virhe: `bad_icon`; virheellinen `icon`-nimi olion kentässä: `bad_item`.
- **Korvaus:** saman tunnisteen lähettäminen uudelleen korvaa kuvan ja piirtää sitä käyttävät ikonit heti uudelleen.
- **Nimiavaruus:** kuvakkeet ovat moduulikohtaisia. Toisen moduulin kuvia ei näe, ja kaksi moduulia voi käyttää samaa tunnistetta eri kuville.
  Kuvakkeet poistuvat moduulin päättyessä.
- **Haku:** olion kuvake = olion oma `icon`, jos se löytyy (moduulin kuva tai isännän `icons/`-tiedosto), muuten tyypin `icon`, muuten
  paikkamerkki (tyypin ensimmäinen kirjain).

Testaus: `debug_scene`-vastauksen olioissa on `icon` (olion oma tunniste) ja `icon_source` (`module`, `file` tai `placeholder`).
PKDesktop-moduuli lähettää tyyppiensä kuvakkeet itse (`spec/icons`-kansiosta) ja [`IconDemo`](java/src/qonduit/demo/IconDemo.java) piirtää
tuotekuvakkeet ohjelmassa.

### 7.11 Tiedostojen pudotus tiedostonhallinnasta (versio 2.7)

Käyttäjä voi raahata tiedostoja toisesta ohjelmasta (esim. tiedostonhallinnasta, X11:n XDND-pudotus, `text/uri-list`) työpöydän tai säiliön
ikkunan ikonille. Isäntä hyväksyy pudotuksen vain, jos olion tyypillä on `define_type`ssä `accepts_files: true` ja pudotuksessa on
vähintään yksi **paikallinen** tiedosto (muut osoitteet ohitetaan). Hyväksyvä ikoni korostuu vihreäksi pudotuksen ajan, ja kohde tulee valituksi.
Isäntä ei lue tiedostoja eikä päätä mitään niillä: se lähettää olion omistajalle tapahtuman

| `event` | Kentät | Milloin |
|---|---|---|
| `item_files_dropped` | `item_id`, `files` | tiedostoja pudotettiin ikonille; `files` on tiedostojen absoluuttiset polut pudotusjärjestyksessä (enintään 100) |

ja moduuli päättää, mitä niillä tehdään (esim. PKDesktop-moduuli kopioi ensimmäisen kelvollisen kuvan työpöydän `images`-kansioon ja asettaa
sen olion kuvakekenttään, `SPEC.md` 4.6). Tyypit, joilla ei ole `accepts_files`, eivät ota pudotusta vastaan, joten käyttöliittymä näyttää
kiellon. Pudotusta ei tueta tyhjälle alueelle eikä hallittujen muiden ohjelmien ikkunoille. Testikomento (`--allow-debug`): `debug_drop_files`
(`item_id`, `files`, `remote`?: lisää ei-paikallisen osoitteen; ikonin säiliön ikkunan pitää olla auki; vastaus `debug_file_drop`: `accepted`) simuloi
pudotuksen Qt:n pudotustapahtumilla.

### 7.14 Tiedostopohjainen työpöytä (versio 2.11)

Lisäykset, joilla moduuli voi näyttää levyn oikeita tiedostoja ja kansioita (PKDesktopin `--session`-tila, `SessionModule`):

- **Kuvakeviitteet.** Olion `icon` (`item_add`, `item_update`) ja valikon kohdan `icon` (10.1) voivat olla moduulin omien kuvakkeiden nimen (7.10) lisäksi
  `theme:<nimi>` (käyttäjän kuvaketeeman kuvake, nimi `[A-Za-z0-9._+-]`, enintään 128 merkkiä) tai `path:/absoluuttinen/polku.png`
  (kuvatiedosto isännän koneella; tiedosto luetaan isännässä ja skaalataan ikonikokoon). Kuvaketta ei löytyessä käytetään tyypin kuvaketta.
  Virheellinen viite hylätään (`bad_item`, valikossa `bad_menu`).
- **`tooltip`** (`item_add`, `item_update`): ikonin oma vihjeteksti (rivinvaihdot sallittu) tyypin ja nimen sijaan.
- **`container_open`** (`item_id`; isäntä → moduuli): käyttäjä avasi säiliön ikkunaksi (tai avasi jo auki olevan uudelleen). Moduuli voi täyttää
  säiliön vasta nyt (esim. kansion sisältö) ja päivittää sen sisällön.
- **`desktop_options`** (`accepts_files`): työpöydän tausta ottaa vastaan tiedostonhallinnasta pudotettuja tiedostoja (7.11). Säiliön ikkunan taustalle pudotus toimii
  säiliötyypeillä, joilla on `accepts_files`. Tapahtuma `background_files_dropped` (`container_id`, `files`, `x`, `y`): `container_id` on säiliön tunniste tai `desktop`.
  Ikonille, joka ei ota tiedostoja vastaan, tarkoitettu pudotus ohjautuu sen säiliön taustalle.
- **Käynnistä-valikko** voi sisältää `icon`-kentän kohdissa ja alivalikoissa, ja valikko vierittyy, jos se ei mahdu ruutuun. Valikon QML hakee kirjoitetulla tekstillä kaikista kohdista.
- **Leikepöytä.** Ikonipaneelilla Ctrl+C, Ctrl+X ja Ctrl+V lähettävät oliot omistavalle moduulille tapahtuman `clipboard_request` (`op`: `copy` tai `cut` ja `items`; `paste` ja `container_id`,
  jolloin se menee säiliön omistajalle, työpöydällä `desktop_options`-moduulille). Moduuli asettaa leikepöydän komennolla **`clipboard_set`** (`files`: absoluuttiset polut, `cut`) — isäntä kirjoittaa
  `text/uri-list`, `x-special/gnome-copied-files` ja `text/plain`, joten muut ohjelmat voivat liittää — ja lukee sen komennolla **`clipboard_get`**, johon isäntä vastaa tapahtumalla `clipboard` (`files`, `cut`).
  Vain oliotyyppejä tai `desktop_options`-valinnan käyttävä moduuli saa käyttää näitä (`not_allowed`). Isäntä ei kopioi tiedostoja itse.
- **Pikanäppäimet:** `wm_set_keys` tuntee myös multimedianäppäimet (`XF86AudioRaiseVolume`, `XF86AudioLowerVolume`, `XF86AudioMute`, `XF86AudioMicMute`, `XF86AudioPlay/Stop/Prev/Next`, `XF86MonBrightnessUp/Down`, `XF86Sleep`, `XF86PowerOff`).
- **Ponnahdusikkunoiden näppäimistö:** isäntä on itse ikkunanhallinta, jolloin Qt ei anna `Qt::Popup`-ikkunalle Qt Quick -näppäinkohdistusta. QML-ponnahdusikkunat (Käynnistä-valikko, kontekstivalikko) saavat natiivit
  näppäimet `host`-olion signaalina `keyPressed(key, text, modifiers)` (QML: `Connections { target: host; function onKeyPressed(key, text, modifiers) {...} }`; `key` on `Qt.Key_*`), ja ulkopuolinen napsautus sulkee ikkunan.
  Testi: `host/tests/test_popupkeys.py` (oikea X11-syöte).

Testit: `host/tests/test_refs.py` (isäntä) ja `tests/test_session.py` (SessionModule oikeaa isäntää vasten, väliaikainen kotikansio).

### 7.15 Usean näytön työpöydät (versio 2.12)

Usealla näytöllä jokaisella näytöllä on **oma työpöytänsä**: oma taustakuva ja oma ikonipaneeli. Tehtäväpalkki on vain **päänäytöllä**, ja ikkunoiden työalue (`wm_area`, nyt myös `x` ja `y`),
suurennus ja oletuspaikat ovat päänäytöllä tehtäväpalkin yläpuolella (muilla näytöillä koko näyttö). Yhdellä näytöllä mikään ei muutu.

- **`subscribe_monitors`** (moduuli → isäntä): tilaa näyttötiedot; vastaus on heti `monitors`-tapahtuma ja sama tapahtuma lähetetään aina, kun näytöt tai päänäyttö muuttuvat.
- **`monitors`** (isäntä → moduuli): vastaus tilaukseen ja aina kun näytöt tai päänäyttö muuttuvat: `monitors`: lista `{name, x, y, width, height, primary}` (työpöydän globaalit koordinaatit)
  ja `primary` (päänäytön nimi). `--monitors`-valinnalla nimet ovat `M1`, `M2`…
- **`set_primary_monitor`** (`name`; tyhjä = isännän oletus): valitsee päänäytön; tehtäväpalkki ja juurityöpöytä (`desktop`) siirtyvät sinne, `wm_area` päivittyy. Tuntematon nimi: `not_found`.
- **`set_monitor_desktop`** (`monitor`, `container_id`; tyhjä tunniste poistaa): näyttö (ei päänäyttö) saa omaksi työpöydäkseen moduulin säiliöolion, jonka sisältö näytetään koko näytön ikonipaneelina. Päänäytöllä näkyy aina
  juurityöpöytä. Virheet: `not_found` (tuntematon tai ei-säiliö), `not_allowed` (näyttö on toisen moduulin tai moduulilla ei ole oliotyyppejä).
- **`hidden: true`** (`item_add`, `item_update`): olio ei näy missään paneelissa; sen lapset näkyvät silti, kun se on näytön työpöytä. Näytön työpöytäsäiliö kannattaa piilottaa.

Näytön työpöydän ikonit toimivat kuten säiliön ikkunassa (raahaus, valinta, nimeäminen, valikot, tiedostojen pudotus). PKDesktop-session säilyttää jokaisen näytön tiedostot kansiossa
`<työpöytäkansio>/.PKDesktop/monitor-<näyttö>` ja tarjoaa tyhjän kohdan valikossa kohdan "Aseta päänäytöksi: …" (valinta muistetaan asetuksissa, `primary.monitor`).
Java: `DesktopApi.onMonitors`, `setPrimaryMonitor`, `setMonitorDesktop`, `addHidden`. Testit: `host/tests/test_desktops.py` ja `test_session_monitors.py`.

### 7.13 Järjestäminen ja ikonikoko

- **`item_arrange`** (`ids`, `parent_id`?, `auto`?): asettelun järjestys on olioiden lisäysjärjestys, ja kiinteän paikan (`x`, `y`) saaneet oliot pysyvät paikoillaan. Komento siirtää annetut oliot järjestyksessä jonon
  loppuun (loput jäävät niiden edelle) ja `auto: true` poistaa paikat, joten tulos on siisti rivitys annetussa järjestyksessä. Vain oman moduulin olioita ja yhden säiliön sisältä; virheet: `not_found` (tuntematon olio tai
  säiliö) ja `bad_request` (olio toisessa säiliössä, `ids` ei lista). PKDesktop käyttää tätä työpöydän ja säiliöiden tyhjän kohdan valikoiden "Järjestä nimen/tyypin mukaan" ja "Automaattinen asettelu" -kohdissa
  (sama järjestys lajitellaan myös moduulin omaan malliin ja tallennetaan).
- **`icon_zoom`** (`direction`: 1 tai −1; isäntä → moduuli): käyttäjä pyöritti hiiren pyörää Ctrl pohjassa ikonipaneelilla. Ikonien koko on teemaa (9.2: `icon_size`, `icon_width`, `icon_height`), joten isäntä vain pyytää:
  tapahtuma lähetetään kaikille moduuleille, joilla on tyyppejä, ja moduuli päättää ja lähettää uudet mitat `set_theme`-viestillä (PKDesktop skaalaa 75–200 % ja tarjoaa työpöydän valikossa "Suurenna/Pienennä ikonit" ja "Oletuskoko").
- Testaus: `debug_wheel` (`container_id`, `delta`, `ctrl`), `debug_scene`in `order` (säiliön id → lasten tunnukset). Testi: `host/tests/test_arrange.py`.

### 7.12 Suuret määrät oliota

Isäntä on mitoitettu kymmenille tuhansille olioille (enintään 100 000 per moduuli, yhteensä rajaton). Käyttäjälle ja moduulille tämä näkyy näin:

- **Vieritys:** paneelin (työpöytä tai säiliön ikkuna) sisältö vierittyy pystysuunnassa, kun ikonit eivät mahdu: hiiren rulla, vierityspalkki
  oikeassa reunassa sekä PageUp, PageDown ja Ctrl+Home/End. Ikonien automaattinen asettelu täyttää rivejä paneelin leveyden mukaan; kiinteät
  paikat (`x`, `y`) ovat asettelun koordinaateissa (origo sisällön vasen yläkulma, ei näkyvän alueen), joten ne pysyvät paikoillaan vierityksestä
  riippumatta. Pudotuksen, luonnin ja tyhjän kohdan valikon `x`,`y` ovat samoja asettelun koordinaatteja.
- **Virtualisointi:** vain näkyvissä olevat ikonit (ja rivi niiden ympärillä) ovat widgettejä, ja ne kierrätetään vieritettäessä, joten muisti ja
  piirto eivät kasva olioiden määrän mukana. Valinta (Ctrl+A, valintakehys, ryhmäpudotus), nimeäminen ja pudotus toimivat myös näkymättömille
  olioille; nimeäminen vierittää olion näkyviin.
- **Tehokkuus:** olion lisäys, siirto ja poisto ovat vakioaikaisia (poisto ei käy sisarusten listaa läpi), ja paneelin asettelu lasketaan
  yhdistettynä hetken (20 ms) päästä muutoksista, joten tuhansien `item_add`-viestien lähetys peräkkäin on nopeaa. Moduulin päättyessä sen kaikki oliot
  poistetaan lineaarisessa ajassa. Mittaus (offscreen): 50 000 olion lisäys ja asettelu alle sekunnissa, 20 000 poistoa alle sekunnissa.
- **Moduulin vastuulla:** `debug_scene` ja muut koko tilan palauttavat testikomennot ovat O(n); moduulin oma tallennus (PKDesktop kirjoittaa koko
  työpöytätiedoston jokaisen muutoksen jälkeen) skaalautuu sen mukaan.

Testikomennot (`--allow-debug`): `debug_pane_info` (`container_id`: vastaus `debug_pane_info`: `total` olioita, `visible_icons` ikoni-widgettejä,
`scroll_y`, `content_height`, `view_height`) ja `debug_scroll` (`container_id`, `y`: vierittää ja vastaa kuten `debug_pane_info`).

### 7.5 Kysymys

`prompt` näyttää tekstikysymyksen (ei estä muuta toimintaa); vastaus tulee tapahtumana `prompt_result`
(`value` on merkkijono tai `null`, jos käyttäjä perui). Sen avulla moduuli voi esimerkiksi kysyä määrän
pudotuksen yhteydessä: pudotus → `item_drop` → `prompt` → `prompt_result` → `item_move` + `drop_result`.

### 7.6 Valikot

Tyhjän kohdan valikko tarjoaa *Uusi `<label>`…* kaikille `creatable`-tyypeille, jotka kohde hyväksyy
(työpöydällä kaikkien moduulien tyypit, säiliössä sen moduulin hyväksytyt tyypit). Nimen kysymisen jälkeen
isäntä lähettää `item_create_request`in. Ikonin valikko: *Avaa*, *Nimeä uudelleen…* (7.9) ja *Poista…* (`item_delete_request`).
Poiston varmistus kuuluu moduulille (esim. `message_box`).

### 7.7 Moduulin päättyminen

Kun moduuli päättyy, sen oliot poistetaan työpöydältä ja säiliöikkunat suljetaan (kuten ikkunat, luku 4).
Isäntä ei tallenna oliotietoja: tallennus on moduulin vastuulla, ja moduuli lähettää sisällön uudelleen
käynnistyessään.

## 8. Täysruudun näkymät (versio 2.0)

Moduuli voi näyttää **täysruudun näkymän**: koko kuoren (työpöydän ja tehtäväpalkin) peittävä sivu, jonka sisältö
rakennetaan samoilla komponenteilla kuin ikkunan (luku 3.2). Näin esimerkiksi kirjautumis-, tervetulo- ja lukitusruutu
ovat moduulin koodia: **isäntä ei tiedä kirjautumisesta mitään**, se vain piirtää näkymän ja välittää syötteen. Tunnukset,
salasanat ja työpöytätiedostot kuuluvat moduulille (`SPEC.md` luku 5.1). PKDesktopin kirjautumis- ja tervetuloruudun
tekstit ja ajat ovat tiedostossa [`screens.xml`](examples/pkdesktop/spec/screens.xml), ulkoasu teemassa (`theme.xml`).

### 8.1 `create_screen`

Kentät: `screen_id` (pakollinen, yksilöllinen samassa nimiavaruudessa kuin `window_id`; sama tunnus kahdesti antaa virheen
`duplicate_window`), `layout` ja `components` kuten `create_window`issa sekä:

| Kenttä | Oletus | Merkitys |
|---|---|---|
| `background` | `"wallpaper"` | teeman taustakuva tai väri (`"#102030"`) |
| `fade_in`, `fade_out` | 0 | häivytys sisään/ulos, ms (0–10000) |
| `hold` | 0 | > 0: näkymä sulkeutuu itsestään tämän ajan jälkeen (ms, enintään 3 600 000) |
| `dismiss` | `"none"` | `click`, `key` tai `any`: käyttäjä voi sulkea näkymän hiirellä ja/tai näppäimellä |
| `margins` | `[0,0,0,0]` | `[vasen, ylä, oikea, ala]`, px |
| `spacing` | tyylin oletus | komponenttien väli, px (0–200) |

**Näppäimistö:** kun täysruudun näkymä avautuu, isäntä ottaa näppäimistökohdistuksen aktiiviselta ohjelman ikkunalta näkymälle (2.14; muuten esim. hakupaletille kirjoitettu teksti menisi ohjelmalle) ja antaa sen takaisin samalle ikkunalle, kun viimeinen näkymä sulkeutuu. Testi: `host/tests/test_screenfocus.py`.

Virheellinen arvo antaa `bad_window`-virheen eikä luo mitään. Komponentit toimivat kuten ikkunassa: `set_property`,
`user_action`-tapahtumat (`button_click`, `text_submitted`...), `close_window` ja `set_title` (ei vaikutusta) käyttävät
`window_id`:nä näkymän tunnusta. Painike, jolla on `default: true`, aktivoituu Enterillä; `autofocus` valitsee
kohdistettavan komponentin. Uusi näkymä tulee aiempien päälle.

### 8.2 Sulkeutuminen

- Moduuli sulkee näkymän komennolla `close_window`; tästä ei tule tapahtumaa.
- Kun näkymä sulkeutuu itsestään tai käyttäjästä, moduuli saa `window_closed`-tapahtuman, jonka `reason` on `timeout`
  (`hold` kului) tai `dismissed` (klikkaus tai näppäin `dismiss`-asetuksen mukaan).
- Moduulin päättyessä sen näkymät poistuvat (kuten ikkunat, luku 4).

### 8.3 Nimetyt tyylit

`style` valitsee ulkoasun teemasta: `clock_big`, `clock_small`, `title`, `subtitle`, `muted`, `text`, `error`, `welcome`
(labelit ja kello), `card` (säiliö: lasimainen kortti), `field` (`text_input`) sekä `primary`, `link`, `bottom_button`
(`button`). Värit ja mitat (`card_bg`, `card_radius`, `accent`, `clock_big_size`...) ovat teemassa (luku 9), joten moduuli
ei määrää pikseleitä eikä värejä.

### 8.4 Sammutuspyyntö

`request_shutdown` (`confirm`, oletus tosi) sammuttaa työpöydän: varmistuksella kuten Käynnistä-valikon *Sammuta* (isännän oma QML-ikkuna `spec/qml/shutdown.qml`,
luku 13: värit teemasta ja tekstit kielipaketista `shutdown.title`, `shutdown.question`, `button.yes`, `button.no`; oletus ja Esc ovat *Ei*; jos ikkunan QML puuttuu, käytetään
Qt:n valintaikkunaa), tai heti
(`confirm: false`). Moduulit saavat `shutdown`-tapahtuman kuten ennenkin.

### 8.5 Kirjautuminen moduulin tehtävänä

Kirjautuminen on siis tavallinen moduulin näkymä (PKDesktopissa ulkoasu on QML:ää, luku 13: `spec/qml/login.qml` ja `welcome.qml`; moduuli antaa QML:lle tekstit,
värit ja tilan `host.data`:lla ja saa tapahtumat `submit`, `toggle` ja `shutdown`): PKDesktop-moduuli näyttää ruudun (`login`), tarkistaa tunnukset itse,
sulkee ruudun, näyttää tervetuloruudun (`welcome`: kuva `%`-koossa, `fade_in`/`hold`/`fade_out`, `dismiss: any`) ja lähettää
sitten oliot. Uloskirjautuminen on Käynnistä-valikon kohta, jonka moduuli itse määrittelee (luku 10) ja josta se saa
`menu_action`-tapahtuman. Salasana kulkee vain moduulin socketin kautta; isäntä ei tallenna eikä kirjaa sitä, ja moduulin pitää
tallentaa vain tiiviste (esim. PBKDF2) ja tyhjentää vastaanotetut merkit käytön jälkeen.

## 9. Teema ja tekstit (versio 1.3)

Isännän **ulkoasu ja kaikki käyttöliittymätekstit ovat moduulin määrättävissä**. Isännässä on sisäänrakennetut oletukset (se toimii
ilman moduulia), ja moduuli ohittaa niistä haluamansa. Asetukset ovat **kerroksia**: jokaisella moduulilla on oma kerroksensa,
osittaiset päivitykset kertyvät, uudemman moduulin kerros voittaa vanhemman, ja kun moduuli päättyy, sen kerros poistuu ja
oletukset (tai muiden moduulien asetukset) palaavat. Muutokset näkyvät heti myös jo avoimissa ikkunoissa.

| `action` | Kentät | Vaikutus |
|---|---|---|
| `set_theme` | `theme` (objekti) | asettaa teeman osia (9.1) |
| `set_strings` | `strings` (objekti: avain → teksti) | asettaa tekstejä (9.2) |

**Virheet:** virheellinen arvo (väärä tyyppi, alue tai väri) hylkää **koko viestin** (`error`, `code` `bad_theme` tai
`bad_strings`, eikä mikään muutu). Tuntemattomat avaimet ohitetaan ja niistä ilmoitetaan virheellä `unknown_theme_keys` tai
`unknown_string_keys` (tunnetut avaimet sovelletaan), jolloin uudempi moduuli toimii vanhemman isännän kanssa.

### 9.1 Teema

```json
{"action":"set_theme","theme":{
  "colors":{"accent":"#E11D48"},
  "metrics":{"taskbar_height":56},
  "wallpaper":{"type":"image","file":"taivas.png","mode":"fill"}}}
```

**Värit** (`colors`): `#RGB`, `#RRGGBB`, `#RRGGBBAA`, `rgb(r,g,b)`, `rgba(r,g,b,a)` (a = 0..1 tai prosentti) tai värinimi.

| Avain | Oletus | Käyttö |
|---|---|---|
| `accent` | `#4F7CFFFF` | korostusväri (painikkeet, valinta, kohdistus) |
| `accent_hover` | `#6B92FFFF` | korostusvärin hover-sävy |
| `button_disabled` | `#5A6078FF` | käytöstä pois olevan painikkeen tausta |
| `card_bg` | `#0E1226AF` | kortin (`card`) tausta |
| `card_border` | `#FFFFFF26` | kortin (`card`) reunus |
| `desktop_icon_tint` | `#EBEEFFFF` | yksiväristen ikonien sävytys tummalla taustalla |
| `desktop_text` | `#F0F3FFFF` | ikonien nimet työpöydällä |
| `drop_accept` | `#3CC878FF` | pudotuskohteen reunus (hyväksyy) |
| `drop_deny` | `#EB5050FF` | pudotuskohteen reunus (hylkää) |
| `error` | `#FF8C8CFF` | virheilmoitusten väri |
| `field_bg` | `#FFFFFF14` | syöttökentän tausta |
| `field_bg_focus` | `#FFFFFF22` | kohdistetun kentän tausta |
| `field_border` | `#FFFFFF2D` | syöttökentän reunus |
| `frame_active` | `#308CC6FF` | ikkunan otsikkopalkki, aktiivinen (kaikki ikkunat, myös muiden ohjelmien) |
| `frame_active_text` | `#FFFFFFFF` | aktiivisen otsikkopalkin teksti |
| `frame_inactive` | `#EFEFEFFF` | ei-aktiivisen ikkunan otsikkopalkki |
| `frame_inactive_text` | `#000000FF` | ei-aktiivisen otsikkopalkin teksti |
| `notice` | `#FBBF24FF` | tehtäväpalkin ilmoitusteksti |
| `panel_bg` | `#F4F5FAFF` | säiliöikkunan tausta |
| `panel_text` | `#1E2130FF` | ikonien nimet säiliöikkunassa |
| `splash_bg` | `#000000FF` | aloitusruudun tausta |
| `taskbar_active` | `#FFFFFF28` | aktiivisen ikkunan painike |
| `taskbar_bg` | `#0C0F20EB` | tehtäväpalkin tausta |
| `taskbar_border` | `#FFFFFF1E` | tehtäväpalkin yläreuna |
| `taskbar_hover` | `#FFFFFF2D` | tehtäväpalkin painikkeen hover |
| `taskbar_text` | `#FFFFFFFF` | tehtäväpalkin teksti |
| `taskbar_text_muted` | `#B4BCDCFF` | tehtäväpalkin päivämäärä |
| `text` | `#EBEEFFFF` | pääteksti tummilla pinnoilla |
| `text_muted` | `#A0A8C8FF` | himmeä teksti (selitteet) |

**Mitat** (`metrics`, kokonaisluvut):

| Avain | Oletus | Alue | Käyttö |
|---|---|---|---|
| `card_radius` | 28 | 0–60 | kortin kulmien pyöristys (px) |
| `clock_big_size` | 84 | 24–200 | suuren kellon (`clock_big`) fonttikoko (px) |
| `control_radius` | 14 | 0–30 | kenttien ja painikkeiden pyöristys (px) |
| `icon_height` | 98 | 48–300 | ikonin ruudun korkeus (px) |
| `icon_margin` | 10 | 0–100 | ikonien reunus ja automaattinen väli (px) |
| `icon_size` | 48 | 16–128 | ikonin kuvan koko (px) |
| `icon_width` | 92 | 48–300 | ikonin ruudun leveys (px) |
| `taskbar_height` | 48 | 24–200 | tehtäväpalkin korkeus (px) |

**Ajat** (`timing`, millisekunteja):

| Avain | Oletus | Alue | Käyttö |
|---|---|---|---|
| `drop_timeout` | 10000 | 1000–120000 | kauanko moduulia odotetaan pudotuksessa |
| `long_press` | 800 | 0–10000 | pitkä painallus (ms) ikonilla tai tyhjässä kohdassa avaa valikon kuin oikea painike (kosketusnäyttö); 0 = pois käytöstä |
| `notice_duration` | 6000 | 500–60000 | tehtäväpalkin ilmoituksen näkymisaika |
| `splash_fade_in` | 1500 | 0–10000 | aloitusruudun häivytys sisään |
| `splash_fade_out` | 900 | 0–10000 | aloitusruudun häivytys pois |
| `splash_hold` | 1300 | 0–10000 | aloitusruudun pito |

**Fontti** (`font`): `family` (teksti, tyhjä = järjestelmän oletus) ja `size` (kokonaisluku 0–48 pt, 0 = oletus).

**Liput** (`flags`, totuusarvoja, oletus kaikki `true`): `taskbar_visible` (koko tehtäväpalkki), `taskbar_start` (Käynnistä-painike),
`taskbar_windows` (ikkunapainikkeet) ja `taskbar_clock` (kello). Piilottamalla osia moduuli voi rakentaa oman tehtäväpalkin tai poistaa sen.

**Taustakuva** (`wallpaper`): `type` (`gradient` oletus tai `image`), `from` ja `to` (liukuvärin päät), `glows` (lista enintään 8
pehmeää värihehkua: `x`, `y` 0–1 ruudun suhteen, `radius` 0,05–3 (suhteessa ruudun suurempaan sivuun) ja `color`), `file` ja `mode`.
Kuva haetaan **nimellä** (vain tiedostonimi, ei polkua) kansioista `spec/wallpapers/` ja `cache_dir/wallpapers/`; `mode` on `fill`
(täyttää, oletus), `fit` (sovittaa), `center` tai `tile`. Jos kuvaa ei löydy, käytetään liukuväriä. Oletus: `from` `#090D1FFF`, `to` `#1E1B4BFF` ja kolme hehkua (`spec/theme.xml`).

### 9.2 Tekstit

Avain → teksti. `{nimi}` korvataan ajon aikana. Tekstit ovat enintään 500 merkkiä. Aikamuotoavaimet (`*_format`) ovat Qt:n
muotoilumerkkijonoja (`HH:mm`, `d.M.yyyy`, `dddd d. MMMM`) ja `locale` on kielikoodi päivämäärien nimille (`fi`, `en`...).

| Avain | Oletus | Paikanvaraajat |
|---|---|---|
| `button.cancel` | Peruuta | – |
| `button.no` | Ei | – |
| `button.ok` | OK | – |
| `button.yes` | Kyllä | – |
| `clock.date_format` | d.M.yyyy | – |
| `clock.time_format` | HH:mm | – |
| `item.delete` | Poista… | – |
| `item.rename` | Nimeä uudelleen… | – |
| `item.name_label` | Nimi: | – |
| `item.new` | Uusi {type}… | type |
| `item.new_title` | Uusi {type} | type |
| `item.open` | Avaa | – |
| `locale` | fi | – |
| `menu.host_name` | Qonduit | – |
| `menu.no_modules` | (ei moduuleja) | – |
| `menu.shutdown` | Sammuta | – |
| `notice.drop_invalid` | Pudotus ei kelpaa | – |
| `notice.drop_rejected` | «{name}» ei hyväksy tätä tyyppiä | name |
| `notice.drop_timeout` | Moduuli ei vastannut pudotukseen | – |
| `notice.module_ended` | {app} päättyi | app |
| `notice.module_start_failed` | Moduulin käynnistys epäonnistui: {name} | name |
| `shutdown.question` | Sammutetaanko Qonduit? | – |
| `shutdown.title` | Sammuta | – |
| `taskbar.start` | Käynnistä | – |
| `window.above` | Pidä päällimmäisenä | tehtäväpalkin ikkunavalikon vähimmäisvalikko (luku 14) |
| `window.close` | Sulje | ikkunakehyksen painikkeen vihje |
| `window.maximize` | Suurenna | – |
| `window.minimize` | Pienennä | – |
| `window.restore` | Palauta | – |

### 9.3 Määrittelytiedostot

Kieliriippumaton määrittely sisältää oletukset XML:nä: [`theme.xml`](examples/pkdesktop/spec/theme.xml) ja [`strings.xml`](examples/pkdesktop/spec/strings.xml). PKDesktop-moduuli
lähettää ne isännälle käynnistyessään, joten **ulkoasun tai kielen vaihtaminen vaatii vain näiden tiedostojen muokkaamisen**.
Niiden oletusarvot ovat samat kuin isännän sisäänrakennetut (testi varmistaa tämän).


## 10. Valikot ja tehtäväpalkki (versio 1.4)

Valikot määrittelee **moduuli**, isäntä piirtää ne. Isännän sisäänrakennetut valikot (ikonin *Avaa*, *Nimeä uudelleen…* ja *Poista…*, tyhjän kohdan
*Uusi …* sekä Käynnistä-valikon moduululuettelo ja *Sammuta*) ovat käytössä vain silloin, kun moduuli ei ole määritellyt omaansa.

### 10.1 Valikon kohdat

Valikko on lista kohtia. Jokainen kohta on objekti:

| Kenttä | Merkitys |
|---|---|
| `type` | `item` (oletus, valittava), `separator`, `header` (ei-valittava otsikko) tai `submenu` (alivalikko) |
| `label` | teksti (pakollinen muille paitsi erottimelle; enintään 200 merkkiä) |
| `id` | valittavan kohdan tunniste (enintään 128 merkkiä); tulee moduulille tapahtumassa |
| `action` | isännän suorittama toiminto `id`:n sijaan; tuettu: `shutdown` (sammutus varmistuksella) |
| `enabled` | `false` = näkyy harmaana (oletus `true`) |
| `icon` | valinnainen kuvake: `theme:<nimi>` tai `path:/polku` (7.14) |
| `check`, `checked` | valintamerkki (2.14; vain `item`): `check` on `"check"` (ruksi) tai `"radio"`, `checked` (oletus `false`) kertoo tilan; moduuli päivittää tilan lähettämällä valikon uudelleen. QML-valikko (`contextmenu`) piirtää merkin |
| `items` | `submenu`n kohdat |

`item`illä pitää olla `id` tai `action`. Rajat: enintään 4 sisäkkäistä tasoa ja 300 kohtaa. Virheellinen valikko hylätään kokonaan
(`error`, `code` `bad_menu`).

### 10.2 Käynnistä-valikko

| `action` | Kentät | Vaikutus |
|---|---|---|
| `set_start_menu` | `items` | asettaa moduulin osan Käynnistä-valikosta (korvaa saman moduulin aiemman; tyhjä lista poistaa osan) |

Usean moduulin osat näkyvät peräkkäin ja niiden väliin tulee erotin; moduulin päättyessä sen osa poistuu. Valinnasta isäntä lähettää
osan omistajalle tapahtuman `{"event":"menu_action","menu":"start","id":"..."}` (`action`-kohdat isäntä hoitaa itse). Kun yksikään
moduuli ei ole määritellyt valikkoa, näkyy isännän oma (otsikko, `~/.config/qonduit/modules/*.json`-moduulit ja *Sammuta*).

### 10.3 Ikonin valikko

`define_type` saa kentän `menu` (lista kohtia). Se korvaa oletuksen (*Avaa*, *Nimeä uudelleen…*, *Poista…*). Tunniste **`rename`** avaa nimen muokkauksen (7.9). Tunnisteet **`open`** (kuten kaksoisklikkaus:
säiliö avautuu isännän ikkunaksi, muu lähettää `item_open`) ja **`delete`** (lähettää `item_delete_request`) suorittaa isäntä; muista
tulee moduulille `{"event":"item_menu","item_id":"...","id":"..."}`. Valikko luetaan aina kun se avataan, joten tyypin
uudelleenmäärittely päivittää sen.

### 10.4 Tyhjän kohdan valikko

Tyhjän kohdan valikossa on ensin luontikohdat *Uusi `<tyyppi>`…* (`creatable`-tyypeistä, protokolla 7.6) ja niiden jälkeen erottimella
moduulin omat kohdat:

- säiliölle: `define_type`n kenttä `background_menu` (vain säiliötyypeille);
- työpöydälle: komento `set_desktop_menu` (`items`; usean moduulin kohdat peräkkäin, moduulin päättyessä poistuvat).

Näissä valikoissa ei ole alivalikkoja (`bad_menu`). Valinnasta tulee omistajalle
`{"event":"background_menu","container_id":"desktop"|<tunniste>,"id":"...","x":..,"y":..}` (klikkauskohta säiliön koordinaateissa).

### 10.5 Tehtäväpalkin osat

Tehtäväpalkin osat (`taskbar_visible`, `taskbar_start`, `taskbar_windows`, `taskbar_clock`) piilotetaan teeman lipuilla (9.1).
Moduuli voi siis piilottaa koko palkin tai vaikkapa vain kellon ja rakentaa tilalle omat ikkunansa.

## 11. Testaus

Isäntä voidaan käynnistää testitilaan `--allow-debug`, jolloin lisäksi tuetaan komentoja (vain testausta varten):
`debug_click` (`window_id`, `target_id`), `debug_activate_row` (`window_id`, `target_id`, `row`),
`debug_screenshot` (`path`), `debug_widgets` (`window_id`: palauttaa tapahtuman `debug_widgets`, jossa komponenttien tekstit),
`debug_close_window` (`window_id`: kuin käyttäjä sulkisi ikkunan), `debug_theme` (palauttaa voimassa olevan teeman ja tekstit)
`debug_ui` (palauttaa isännän käyttöliittymän nykyiset tekstit ja mitat),
`debug_start_menu` / `debug_start_click` (`id`), `debug_item_menu` / `debug_item_menu_click` (`item_id`, `id`) ja
`debug_background_menu` / `debug_background_menu_click` (`container_id`, `id`, `x`, `y`) valikoiden tarkastukseen ja valintaan, `debug_screen_dismiss` (`window_id`, `kind`: `click`/`key` – simuloi klikkausta tai näppäintä näkymälle, vastaus `debug_dismiss` kentällä `closed`), `debug_type` (`window_id`, `target_id`, `text`: kirjoittaa kenttään) ja `debug_state` (palauttaa tapahtuman `debug_state`, jossa ikkunat ja näkymät (`screen`: tosi), avoimet kysymykset ja viestiruudut) sekä
oliotyöpöydälle `debug_drop` (`item_id`, `target_id`, `x`, `y`, `copy`), `debug_open` (`item_id`),
`debug_request_delete` (`item_id`), `debug_request_create` (`parent_id`, `type`, `name`) ja `debug_scene`
(palauttaa tapahtuman `debug_scene` olioista ja avoimista säiliöikkunoista).
Moduuli voi näin testata protokollaa ilman näyttöä (`QT_QPA_PLATFORM=offscreen`).

## 12. Ikkunanhallinta (X11, versiot 2.1–2.3)

Qonduit voi toimia **X11-ikkunanhallitsijana**: muiden ohjelmien ikkunat tulevat työpöydälle samanlaisina ikkunoina kuin moduulien
ikkunat (kehys, otsikko, pienennys, tehtäväpalkin painike). Hallinta alkaa, kun kuori on näkyvissä, ja vain jos mikään muu
ikkunanhallitsija ei ole käynnissä (muuten isäntä toimii ennallaan) ja alusta on X11 (`--no-wm` kytkee pois). Wayland-istuntoa ei tueta.
Työnjako: isäntä hoitaa nopeat asiat (kehykset, raahaus, koonmuutos, kohdistus), **moduuli päättää säännöt** (sijoittelu, koko,
tila, kehys, tehtäväpalkki) ja voi ohjata ikkunoita komennoilla. Kun ikkunanhallinta ei ole käytössä, kaikki `wm_*`-komennot
vastaavat virheellä `no_wm`.

### 12.1 Mekanismi (versio 2.1)

- **Kohdistus:** uusi ikkuna aktivoituu; klikkaus ikkunan sisään aktivoi sen ja klikkaus välitetään silti ohjelmalle. Näppäimistö
  seuraa aktiivista ikkunaa. Qonduitin oma ikkuna (esim. kirjautumiskenttä) saa näppäimistön takaisin klikkauksella.
- **Sulkeminen:** kehyksen sulkupainike lähettää `WM_DELETE_WINDOW` (ohjelma voi kysyä tallennusta); jos ohjelma ei tue sitä,
  yhteys katkaistaan. Ikkuna poistuu, kun ohjelma sulkee sen tai kuolee, tai piilottaa sen itse (withdraw).
- **Koko ja paikka:** ikkuna saa pyytämänsä koon (ei alle 120×60 px), ellei sääntö toisin määrää; oletuspaikka on porrastus.
  Ohjelman myöhemmät koko- ja paikkapyynnöt (`ConfigureRequest`) eivät muuta kehystä; ohjelmalle ilmoitetaan voimassa oleva geometria.
- **Otsikko:** `_NET_WM_NAME` tai `WM_NAME`; muutokset päivittyvät.
- **Rajaukset:** `_NET_WM_WINDOW_TYPE_DOCK` ja `_DESKTOP` -ikkunat näytetään sellaisenaan ilman kehystä; override-redirect-ikkunat
  (valikot, vihjeet) ja Qonduitin omat ikkunat (valintaikkunat) jäävät hallitsematta. Ennen Qonduitia avatut ikkunat otetaan hallintaan
  käynnistyksessä. Qonduitin päättyessä hallitut ikkunat palautetaan juureen ja jäävät eloon.
- **EWMH:** `_NET_SUPPORTING_WM_CHECK` (nimi `Qonduit`), `_NET_CLIENT_LIST`, `_NET_ACTIVE_WINDOW` (myös asiakasviesteinä:
  `wmctrl -a`), `_NET_CLOSE_WINDOW` (`wmctrl -c`), `_NET_NUMBER_OF_DESKTOPS` (1), `WM_STATE` ja `WM_CHANGE_STATE` (pienennys).
- **Telakat (strut):** `_NET_WM_WINDOW_TYPE_DOCK`-ikkunan `_NET_WM_STRUT_PARTIAL` (tai `_NET_WM_STRUT`) varaa reunan: isäntä siirtää työpöydän ja tehtäväpalkin sen alta (usean telakan suurin vaatimus kullakin reunalla),
  julkaisee `_NET_WORKAREA`n ja palauttaa alueen telakan kadotessa; suurennetut ikkunat täyttävät vain jäljelle jäävän alueen. `debug_wm` kertoo `struts`. Testi: `host/tests/test_strut.py`.
- **Huomiopyyntö ja koko ruutu:** `WM_HINTS`in urgency-lippu ja `_NET_WM_STATE_DEMANDS_ATTENTION` merkitsevät ikkunan (`urgent` wm-kuvauksessa ja tehtäväpalkin `tasks`-listassa), ja QML-palkki korostaa painikkeen;
  aktivointi kuittaa sen (aktiivinen ikkuna ei merkitty). `_NET_WM_STATE_MAXIMIZED_*` käsitellään suurennuksena. `_NET_WM_STATE_FULLSCREEN` (viestinä tai ohjelman omana ominaisuutena ennen kartoitusta; myös sääntö `state: fullscreen`) täyttää koko ruudun:
  ikkuna suurennetaan, moduulin QML-kehys piilottaa otsikkopalkkinsa ja reunuksensa (`WindowFrame::setChrome`; Qt:n oma kehys jää näkyviin), tehtäväpalkki ja telakoiden reunavaraukset väistyvät niin kauan kuin koko ruudun
  ikkuna on aktiivinen ja näkyvissä, ja `_NET_WM_STATE` kertoo tilan ohjelmalle. Tila palautuu poistettaessa, toista ikkunaa aktivoitaessa ja ikkunan sulkeutuessa. `fullscreen` näkyy wm-kuvauksessa.
- **Kokovihjeet:** `WM_NORMAL_HINTS`in pienin ja suurin koko (`PMinSize`, `PMaxSize`) rajaavat ikkunan alkukoon, kehyksen reunoista vedon, `wm_move_resize`n ja suurennuksen ulkopuolisen koon; vihjeiden muutos
  (jossa rajat ovat mukana) päivittyy. Qt kirjoittaa upotetun ikkunan vihjeet itse uudelleen ilman rajoja, joten rajojen poistaminen jälkikäteen ei päivity. Kasvatusaskeleet (`PResizeInc`, `PBaseSize`) ja kuvasuhde (`PAspect`) pakotetaan, kun käyttäjä vetää ikkunaa kehyksen reunasta tai kulmasta (vastakkainen reuna pysyy paikallaan); säännöt (12.3) ja moduulin komennot (`wm_move_resize`)
  antavat tarkan koon pelkillä rajoilla (pienin/suurin).
  `min_size`, `max_size` ja `resize_inc` näkyvät wm-kuvauksessa. Testi: `host/tests/test_wmhints.py`.
- **Sijoittelu ilman sääntöä:** jos ohjelma on määrännyt ikkunan paikan (`WM_NORMAL_HINTS` USPosition tai PPosition; pelkkä PPosition paikassa 0,0 ei lasketa), paikka kunnioitetaan ja rajataan työalueelle; muuten ikkunat porrastetaan. `notification`-tyypin ikkuna (`_NET_WM_WINDOW_TYPE_NOTIFICATION`) on oletuksena kehyksetön, ilman tehtäväpalkin painiketta ja kohdistusta, pyydetyssä paikassa; säännöt ohittavat nämä.
- **Ikkunatyyppi:** ikkuna on `splash`, jos sillä on `_NET_WM_WINDOW_TYPE_SPLASH` (aloituskuva); `dialog`, jos sillä on `WM_TRANSIENT_FOR` tai `_NET_WM_WINDOW_TYPE_DIALOG`; muuten `normal`.

### 12.2 Tapahtumat ja komennot (versio 2.2)

Ikkunan kuvaus (`window`): `xid`, `title`, `class` (WM_CLASS-luokka), `instance`, `type` (`normal`/`dialog`/`splash`/`notification`), `x`, `y`, `width`,
`height` (**asiakasalue**, ohjelman oma sisältö ilman kehystä, työpöytäalueen koordinaateissa), `state` (`normal`, `maximized`,
`minimized`), `visible` (epätosi myös toisen työtilan ikkunalle), `active`, `decorated`, `taskbar`, `workspace` (0 alkaen, -1 = kaikki) ja
`frame` (`left`, `top`, `right`, `bottom`: kehyksen reunat asiakasalueen ympärillä px; niillä asetellaan ikkunat kehys mukaan lukien).

| `action` | Kentät | Vaikutus |
|---|---|---|
| `wm_subscribe` | – | alkaa lähettää ikkunatapahtumat; ensin `wm_area` ja jokaisesta olemassa olevasta ikkunasta `wm_window_added` |
| `wm_unsubscribe` | – | lopettaa tapahtumat (myös yhteyden päättyessä) |
| `wm_list` | – | vastaus `wm_windows`: `windows` ja `area` |
| `wm_set_rules` | `rules` | moduulin ikkunasäännöt (12.3); korvaa tämän moduulin aiemmat; virhe `bad_rules` |
| `wm_move_resize` | `xid`, `x`?, `y`?, `width`?, `height`? | asettaa asiakasalueen paikan ja/tai koon (leveys, korkeus ≥ 50); palauttaa suurennetun tai pienennetyn ikkunan normaaliksi |
| `wm_state` | `xid`, `state` | `normal`, `maximized` tai `minimized` |
| `wm_activate` | `xid` | tuo ikkunan etualalle ja kohdistaa sen |
| `wm_close` | `xid` | pyytää ohjelmaa sulkemaan ikkunan (12.1); poistuminen tulee tapahtumana |

Virheet: `no_wm`, `bad_rules`, `not_found` (tuntematon `xid`), `bad_wm_command` (virheellinen arvo).

| `event` | Kentät | Milloin |
|---|---|---|
| `wm_area` | `width`, `height` | tilauksen alussa ja työpöytäalueen koon muuttuessa (ikkunoiden koordinaatisto, tehtäväpalkki pois lukien) |
| `wm_window_added` | `window` | uusi ikkuna (säännöt on jo sovellettu) |
| `wm_window_removed` | `xid` | ikkuna suljettiin, ohjelma kuoli tai piilotti sen |
| `wm_window_changed` | `xid`, `title` | otsikko muuttui |
| `wm_window_activated` | `xid` | aktiivinen ikkuna vaihtui (0 = ei muiden ohjelmien ikkunaa, esim. Qonduitin oma) |
| `wm_window_state` | `xid`, `state` | tila muuttui (myös käyttäjän pienennys ja suurennus kehyksestä) |
| `wm_window_above` | `xid`, `above` | ”pidä päällimmäisenä” muuttui (2.14; luku 14) |

Paikan ja koon muutokset käyttäjän raahatessa eivät lähetä tapahtumaa; `wm_list` antaa ajantasaisen geometrian.

### 12.3 Ikkunasäännöt

`wm_set_rules` ottaa listan sääntöjä. Sääntö on objekti, jonka kentät ovat `match` (ehdot) ja toimet:

| Kenttä | Arvo | Merkitys |
|---|---|---|
| `match.class` | merkkijono | WM_CLASS-luokka tai -instanssi, kirjainkoolla ei väliä |
| `match.title_contains` | merkkijono | otsikko sisältää tekstin (kirjainkoolla ei väliä) |
| `match.type` | `normal`/`dialog`/`splash`/`notification` | ikkunatyyppi |
| `place` | `cascade` (oletus), `center`, `client`, `top_left`, `top_right`, `bottom_left`, `bottom_right` | sijoitus työpöytäalueella; `client` = ohjelman oma pyytämä paikka |
| `x`, `y` | kokonaisluvut (annetaan yhdessä) | kiinteä paikka (voittaa `place`n) |
| `workspace` | -1–15 | työtila, johon ikkuna avautuu (-1 = kaikki; liian suuri luku rajataan viimeiseen työtilaan); avautuu piilossa, jos se ei ole nykyinen |
| `width`, `height` | 50–16384 | koko (asiakasalue) |
| `state` | `normal`, `maximized`, `minimized`, `fullscreen` | alkutila; `fullscreen` täyttää työpöytäalueen ilman kehystä (tehtäväpalkki jää näkyviin) |
| `decorated` | totuusarvo | epätosi: ei kehystä eikä otsikkopalkkia (ei raahausta) |
| `taskbar` | totuusarvo | epätosi: ei painiketta tehtäväpalkissa |

Ehdoton sääntö (ei `match`ia) osuu kaikkiin. **Ratkaisu:** kerroksista (yksi per moduuli, uusin ensin) ja kerroksen säännöistä
(järjestyksessä) jokaisen ominaisuuden asettaa ensimmäinen sitä määrittelevä osuva sääntö. Enintään 500 sääntöä. Tuntematon kenttä tai
virheellinen arvo hylkää koko listan (`bad_rules`, jolloin aiemmat säännöt pysyvät). Moduulin päättyessä sen säännöt perutaan.
PKDesktop-moduuli lukee säännöt tiedostosta [`windows.xml`](examples/pkdesktop/spec/windows.xml).

### 12.3b Useat näytöt

Usealla näytöllä kuori peittää koko työpöydän (kaikkien näyttöjen yhdiste; kehyksetön ikkuna), tehtäväpalkki on sen alareunassa. Näytöt tulevat Qt:ltä tai `--monitors "x,y,LxK;x,y,LxK"` -valinnasta (työpöytäalueen
koordinaatit; hyödyllinen, kun Qt ei näe näyttöjä, esim. pelkkä Xinerama). Usean näytön tilassa suurennus (`maximized`, myös `fullscreen`) täyttää **sen näytön, jolla ikkuna on**, ja palautus muistaa edellisen koon ja paikan;
koon asettaminen komennolla tai käyttäjän raahaus poistaa täytön. Reunaan kiinnitys toimii näytön reunoihin: vasen/oikea reuna = näytön puolikas, yläreuna = näytön täyttö. Yhdellä näytöllä käytetään Qt:n omaa suurennusta.
Testi: `host/tests/test_monitors.py`.

### 12.4 Kehysten ulkoasu

Kaikkien ikkunoiden (myös moduulien omien) otsikkopalkin värit tulevat teemasta: `frame_active`, `frame_active_text`,
`frame_inactive`, `frame_inactive_text` (luku 9). Teeman vaihtaminen päivittää avoimet ikkunat. Otsikkopalkin voi korvata moduulin QML:llä (luku 13.6, `windowframe`).
### 12.5 Pikanäppäimet (versio 2.3)

| `action` | Kentät | Vaikutus |
|---|---|---|
| `wm_set_keys` | `keys` | asettaa moduulin globaalit pikanäppäimet; korvaa tämän moduulin aiemmat; virhe `bad_keys` |

`keys` on lista olioita `{"id": "...", "key": "Super+Shift+Return"}`. Yhdistelmä on muokkaimia (`Ctrl`, `Alt`, `Shift`, `Super`; myös `Mod1`,
`Mod4`, `Win`, `Meta`) ja yksi näppäin: kirjain, numero, `F1`–`F12`, `Return`, `Tab`, `Escape`, `Space`, `BackSpace`, `Delete`, `Insert`,
`Home`, `End`, `PageUp`, `PageDown`, `Left`, `Right`, `Up`, `Down`, `Print`, `minus`, `plus`, `comma`, `period`, `slash`, `backslash`, `equal`,
`semicolon`, `apostrophe`, `grave`. Isäntä kaappaa yhdistelmät koko ruudulta (myös silloin, kun muun ohjelman ikkuna on aktiivinen), eikä
Caps Lock tai Num Lock estä niitä. Painalluksesta moduuli saa tapahtuman `wm_key` (`id`); vain yhdistelmän omistava moduuli saa sen.

- Enintään 200 kohtaa; `id` 1–64 merkkiä ja yksilöllinen; sama yhdistelmä kahdesti (esim. `Super+a` ja `super+A`) on virhe. Virheellinen lista
  hylätään kokonaan ja aiemmat näppäimet pysyvät.
- Jos kaksi moduulia kaappaa saman yhdistelmän, uudempi kerros voittaa; sen päättyessä vanhempi palaa voimaan. Jos jokin toinen X-ohjelma
  on jo kaapannut yhdistelmän, isäntä lähettää tapahtuman `wm_key_failed` (`ids`: epäonnistuneiden kohtien tunnukset); muut kohdat toimivat.
- Moduulin päättyessä sen pikanäppäimet perutaan.

### 12.6 Työtilat (versio 2.3)

Ikkunalla on työtila (0 alkaen) tai se näkyy kaikissa (-1). Vain nykyisen työtilan ikkunat ovat näkyvissä ja tehtäväpalkissa; muut piilotetaan
(tila `normal`/`maximized` säilyy, ja pienennetty ikkuna pysyy pienennettynä palatessa). Työtiloja on oletuksena yksi. Kun niitä on useampi,
tehtäväpalkissa on työtilapainikkeet. Työtilat koskevat muiden ohjelmien ikkunoita; moduulien omat ikkunat näkyvät aina.

| `action` | Kentät | Vaikutus |
|---|---|---|
| `wm_set_workspaces` | `count` (1–16), `names`? | asettaa työtilojen määrän ja nimet (enintään 32 merkkiä; puuttuva nimi on numero); vähennys siirtää ikkunat viimeiseen jäljelle jäävään |
| `wm_workspace` | `index` | vaihtaa työtilaa; aktivoi työtilan edellisen aktiivisen (tai päällimmäisen) ikkunan |
| `wm_move_to_workspace` | `xid`, `workspace` | siirtää ikkunan työtilaan (-1 = kaikki) |

Tapahtumat: `wm_workspace` (`index`, `count`, `names`; tilauksessa heti ja jokaisen muutoksen jälkeen) ja `wm_window_workspace` (`xid`, `workspace`).
Virheet: `bad_wm_command`, `not_found`. EWMH: `_NET_NUMBER_OF_DESKTOPS`, `_NET_CURRENT_DESKTOP` (myös asiakasviestinä: `wmctrl -s`) ja
`_NET_WM_DESKTOP` (myös asiakasviestinä).

### 12.7 Asettelut ja politiikka Javassa

Asettelut (ruudukko, pääikkuna + pino...) eivät ole isännän tehtävä: moduuli laskee suorakulmiot ja asettaa ikkunat `wm_move_resize`llä. Java-kirjastossa
`WmLayouts` (ruudukko, pääikkuna + pino) ja `HostWm.placeOuter` (asettaa ikkunan kehys mukaan lukien kuvauksen `frame`-reunoilla) tekevät tämän.
PKDesktop-moduuli toteuttaa kokonaisen politiikan tiedoston [`keys.xml`](examples/pkdesktop/spec/keys.xml) pohjalta ([`WmPolicy`](examples/pkdesktop/src/pkdesktop/app/WmPolicy.java)):
työtilat, pikanäppäimet, ikkunoiden kierto, suurennus, sulkeminen ja asettelun vaihto työtilakohtaisesti.

### 12.8 Testaus

Testikomennot (`--allow-debug`): `debug_wm` (vastaus `debug_wm`: `enabled` ja `windows`), `debug_wm_close` ja `debug_wm_activate`
(`xid`). Testit: `host/tests/test_wm.py` (Xephyr, xterm, xdotool, wmctrl).

## 13. QML-komponentti (versio 2.8)

Komponentti `qml` näyttää **QML-ulkoasun** ikkunan (tai täysruudun näkymän) sisällä: ulkoasu, animaatiot ja sommittelu ovat QML:ää, logiikka pysyy moduulissa.
Moduuli lähettää QML-tekstin komponentin kentässä `source`; isäntä ajaa sen Qt Quickilla (ohjelmistopiirto, joten Xephyr ja ympäristöt ilman GL:ää
toimivat; `QONDUIT_QML_GL=1` käyttää GPU:ta; Controls-tyyli on Basic).

```json
{"type": "qml", "id": "ui", "data": {"count": 0},
 "source": "import QtQuick\nRectangle { color: 'navy'\n  Text { text: host.data.count; color: 'white' }\n  MouseArea { anchors.fill: parent; onClicked: host.send('lisaa') } }"}
```

- **Kentät:** `id` ja `source` ovat pakollisia; `data` (objekti) antaa `host.data`:n alkuarvot; `background` (väri) on tausta (oletus ikkunan väri);
  `stretch` on oletuksena 1. QML:n juuren pitää olla visuaalinen kohde (`Item`, `Rectangle`...). Virhe: `bad_qml` (viestissä rivi:sarake) ja ikkunaa ei luoda.
- **`host`-olio** on QML:n ainoa yhteys moduuliin:
  - `host.data` on moduulin asettama arvokartta; sitomukset (`text: host.data.count`) päivittyvät, kun moduuli muuttaa sitä.
  - `host.send(nimi, arvo)` lähettää moduulille tapahtuman: `user_action`, jonka `action_type` on `qml_event`, `target_id` komponentin `id` ja lisäkentät
    `name` (1–64 merkkiä) ja `value` (JS-arvo JSONina: objekti, taulukko, merkkijono, luku, totuusarvo tai null; arvo saa olla enintään 64 kt, muuten
    tapahtuma pudotetaan). `form_state` on tyhjä sen osalta (QML ei ole syöttökenttä).
  - QML:n ajonaikainen virhe tai varoitus lähetetään moduulille tapahtumana `user_action` (`action_type` `qml_error`, kenttä `message`), enintään 20 kertaa komponenttia kohden.
- **Moduulin asetukset** (`set_property`, `target_id` = komponentti): `data` (objekti; yhdistää: annetut avaimet muuttuvat, muut säilyvät, null poistaa avaimen),
  `data.<avain>` (yksi arvo; null poistaa) ja `source` (korvaa QML:n; virhe `bad_qml` jättää vanhan voimaan). Muu ominaisuus: `bad_property`.
- **Rajat:** QML-teksti enintään 256 kt.
- **Hiekkalaatikko** (suojaa virheiltä ja kömpelöiltä kiertoteiltä; ei turvaraja pahantahtoista saman käyttäjän prosessia vastaan, koska moduuli ajaa muutenkin
  käyttäjän oikeuksilla, ks. luku 1):
  - Sallitut importit (otsikossa, versio ja `as` sallittu): `QtQuick`, `QtQuick.Controls`, `QtQuick.Layouts`, `QtQuick.Shapes`, `QtQml`, `QtQml.Models`.
    Muut importit, tiedosto-/hakemistoimportit sekä `pragma` ja `.import` hylätään.
  - Kielletyt tunnisteet: `XMLHttpRequest`, `createQmlObject`, `createComponent`, `Qt.include`, `openUrlExternally`, `WorkerScript`, `LocalStorage`, `eval(`, `Function(`.
  - Verkko on estetty (verkkoresurssi, esim. `Image { source: "http://…" }`, päättyy virheeseen), ja URL-vartija sallii vain `qrc:`- ja `data:`-osoitteet
    sekä Qt:n omat moduulit: `file:`-osoitteet (myös `Image`, `Loader`) epäonnistuvat.
- **Käyttö:** ikkunassa ja täysruudun näkymässä (`create_screen`) sekä sekoitettuna muihin komponentteihin. Java: `Ui.qml(id, source).data(Map)`,
  `HostWindow.onQmlEvent`, `onQmlError`, `setQmlData`, `setQml`; esimerkki [`QmlDemo`](java/src/qonduit/demo/QmlDemo.java).

`debug_shutdown_dialog` (`answer`?: `yes`, `no`, `escape`, `enter`) palauttaa sammutusvahvistuksen tilan (`open`, `title`, `question`, `buttons`, `default_focus`) ja vastaa siihen.
Testikomennot (`--allow-debug`; `object` = kohteen `objectName`, tyhjä = juuri; kohde haetaan sekä QObject- että visuaalisesta kohdepuusta, joten Repeaterin
delegaatit löytyvät): `debug_qml_set` (`object`, `property`, `value`), `debug_qml_invoke` (`object`, `method`, esim. `click`; pois käytöstä oleva kohde ohitetaan),
`debug_qml_type` (`object`, `text`, `replace`?: kohde saa kohdistuksen ja saa tekstin näppäinpainalluksina) ja `debug_qml_key` (`object`, `key`: `return`, `enter`,
`escape`, `tab`, `backtab`, `up`, `down`, `delete`, `backspace`, `ctrl+a`, `ctrl+z`, `ctrl+shift+z`) sekä `debug_qml` (`window_id`, `target_id`, `object`?, `property`?: vastaus `debug_qml`: `status` (QQuickWidget: 0 null, 1 ready, 2 loading, 3 error),
`width`, `height` ja `value` = juuriolion ominaisuus) ja `debug_qml_click` (`window_id`, `target_id`, `x`, `y`: hiiren napsautus komponenttiin). Testi: `host/tests/test_qml.py`.


### 13.6 Tehtäväpalkin ja Käynnistä-valikon QML (versio 2.10)

Isäntä ei sisällä omaa tehtäväpalkin tai Käynnistä-valikon ulkoasua: ne tulevat moduulilta. Viesti `set_shell_qml` (`target`: `taskbar`, `startmenu`, `shutdown`, `rename`, `newname`, `contextmenu`, `windowframe`, `iconpane`, `statusbar`, `dragghost`, `tooltip`, `wallpaper` tai `dialog`; `source`?:
QML-teksti; `data`?: objekti, joka yhdistyy `host.data`-arvoihin) asettaa ulkoasun. Virheestä (`bad_qml`: tuntematon kohde, virheellinen QML, `data` ilman aiemmin lähetettyä
`taskbar`-QML:ää) kerrotaan, eikä mikään muutu. Asetus on moduulikohtainen ja kerroksellinen (kuten teema): voimassa on uusimman lähteen asettaneen moduulin QML, `data` yhdistyy alimmasta ylimpään, ja kun moduulin yhteys katkeaa, sen kerros poistuu ja edellinen palaa. Kun kerroksia ei ole, isäntä käyttää Qt-widgetteihin (palkki) ja QMenu-valikkoon perustuvaa varavaihtoehtoa. Auki olevat ikkunat päivittävät kehyksensä uuteen QML:ään; jos kerrokset poistuvat kokonaan, ne säilyttävät viimeisen.
Ilman moduulin QML:ää isäntä käyttää niitä myös muuten, joten isäntä toimii yksinäänkin (luku 6).

- **`taskbar`** (esimerkki [`spec/qml/taskbar.qml`](examples/pkdesktop/spec/qml/taskbar.qml)): isäntä päivittää `host.data`-arvot `colors` (teeman `taskbar_*`, `accent`, `notice`),
  `flags` (`visible`, `start`, `windows`, `clock`), `height`, `startText`, `startIcon` (data-URL), `notice`, `tasks` (`[{id, title, active, urgent}]`, `tasksNonce`) ja
  `workspaces` (`{count, current, names}`, `wsNonce`). Moduulin data: kellon `locale`, `timeFormat`, `dateFormat` (QML pitää ajan itse). Tapahtumat isännälle
  (`host.send`): `start` (`x`: painikkeen vasen reuna), `task` (`id`), `taskMenu` (`id`, `x`, `y`: oikea painike ikkunapainikkeessa, luku 14), `workspace` (`index`); isäntä toteuttaa ne itse (ikkunan palautus/pienennys, työtilan vaihto, valikko).
  **Muut tapahtumat** (2.14; esim. oma käynnistinpainike `host.send("launch", {id: "xterm"})`) isäntä välittää QML:n asettaneelle moduulille tapahtumana `{"event":"shell_qml_event","target":"taskbar","name":…,"value":…}`, jolloin paneelin omat osat (käynnistimet, äänenvoimakkuus, akku…) ovat kokonaan QML:ää ja Javaa. Data kulkee toiseen suuntaan `set_shell_qml`in `data`-kentällä.
- **Ilmoitusalue** (`taskbar`-QML:n datassa `tray`, `trayNonce`; luku 13.7): isäntä näyttää työpöydällä pyörivien ohjelmien kuvakkeet, jos tehtäväpalkin QML piirtää ne.
- **`startmenu`** (esimerkki [`spec/qml/startmenu.qml`](examples/pkdesktop/spec/qml/startmenu.qml)): ponnahdusikkuna palkin yläpuolella. `host.data.items` on `set_start_menu`-viestin
  sisältö riveinä (`kind`: `item`, `separator`, `header`, `submenu` + `children`; `label`, `enabled`, `ref`), `colors` teemasta; moduulin `data` yhdistyy. Tapahtumat:
  `choose` (`ref`: valinta → isäntä sulkee valikon ja lähettää `menu_action`) ja `close`.
- **`shutdown`** (esimerkki [`spec/qml/shutdown.qml`](examples/pkdesktop/spec/qml/shutdown.qml)): sammutusvahvistuksen modaalinen ikkuna (440×190). `host.data`: `colors`
  (`panel_bg`, `panel_text`, `accent`, `accent_hover`), `title`, `question`, `yes`, `no` (kielipaketista); moduulin `data` yhdistyy. Tapahtuma: `answer` (`{button: "yes" | "no"}`);
  `yes` lähettää `shutdown`-tapahtuman. Ilman moduulin QML:ää isäntä näyttää Qt:n valintaikkunan.
- **`rename`** (esimerkki [`spec/qml/rename.qml`](examples/pkdesktop/spec/qml/rename.qml)): olion nimen muokkain ikonin nimen päällä (leveys vähintään 110 px, korkeus 26 px). `host.data`: `colors`
  (`field_bg`, `field_bg_focus`, `field_border`, `accent`, `text`, `desktop_text`, `error`), `text` (nykyinen nimi), `maxLength` (128); moduulin `data` yhdistyy. Tapahtumat:
  `commit` (`{text}`, Enter) ja `cancel` (Esc); kohdistuksen menetys vahvistaa nimen (isäntä lukee kentän, jonka `objectName` on `field`). Isäntä lähettää `item_rename_request`
  vain, jos nimi muuttui. Ilman moduulin QML:ää tai QML:n latausvirheessä käytetään QLineEditiä.
- **`newname`** (esimerkki [`spec/qml/newname.qml`](examples/pkdesktop/spec/qml/newname.qml)): uuden olion nimikysely, kun käyttäjä valitsee valikosta luontikohdan (`Uusi …`). Modaalinen ikkuna
  (420×200). `host.data`: `colors` (`panel_bg`, `panel_text`, `accent`, `accent_hover`, `field_border`), `title` ("Uusi {tyyppi}"), `label`, `ok`, `cancel` (kielipaketista), `text` (alkuarvo,
  tyhjä); moduulin `data` yhdistyy. Vastaus: `answer` (`{button: "ok", value}` tai `{button: "cancel"}`); isäntä lähettää `item_create_request`in vain, kun nimi (trimmattu) ei ole tyhjä.
  Yksi kysely kerrallaan. Ilman moduulin QML:ää tai latausvirheessä käytetään QInputDialogia.
- **`contextmenu`** (esimerkki [`spec/qml/contextmenu.qml`](examples/pkdesktop/spec/qml/contextmenu.qml)): olion valikko sekä työpöydän ja säiliön tyhjän kohdan valikko (luku 10) ponnahdusikkunana
  hiiren kohdalla (pidetään ruudun sisällä). `host.data`: `items` (rivit kuten `startmenu`: `kind` `item`/`separator`/`header`/`submenu` + `children`, `label`, `enabled`, `ref`; ilmoitusalueen valikoissa lisäksi valinnaiset `icon` (data-URL), `shortcut` (esim. `Ctrl+Q`), `check` (`check`/`radio`) ja `checked`), `colors`
  (`panel_bg`, `panel_text`, `accent`, `field_border`); moduulin `data` yhdistyy. Tapahtumat: `choose` (`ref`) ja `close`; isäntä sulkee valikon ja toteuttaa valinnan (`item_menu`,
  `background_menu` tai `item_create_request`). Yksi valikko kerrallaan; ilman moduulin QML:ää tai latausvirheessä käytetään QMenua.
- **`windowframe`** (esimerkki [`spec/qml/windowframe.qml`](examples/pkdesktop/spec/qml/windowframe.qml)): Ikkunan (oma ylätason X-ikkuna, `FrameWindow`) otsikkopalkki. Uudet ikkunat (moduulien ikkunat, olioiden säiliöikkunat ja muiden ohjelmien
  X11-ikkunat, joille sääntö ei kiellä kehystä) saavat kehyksen QML:stä; jo auki olevat säilyttävät omansa. Ikkuna on kehyksetön alikkuna, jonka sisällä on otsikkopalkki ja sisältö, joten
  ikkunanhallinta (koot, kehyksen mitat `frame`, `decorated`) toimii kuten ennen. Koko kehyksen pinta (reunus ja otsikkopalkki) on QML:ää (värit teemasta); isäntä asettaa ikkunan sisällön reunusten ja otsikon sisään, hoitaa koonmuutoksen reunoista ja kulmista (reunuksella ei ole QML:n hiirikohteita)
  sekä toteuttaa tapahtumat. `host.data`: `colors` (`frame_active`, `frame_active_text`, `frame_inactive`, `frame_inactive_text`, `accent`), `title`, `active`, `maximized`;
  moduulin `data` voi antaa `titleHeight` (oletus 30) ja `border` (oletus 4). Tapahtumat: `activate`, `move` (`dx`, `dy`), `moveEnd` (`x`, `y`: raahaus päättyi; työpöytäalueen vasempaan tai oikeaan reunaan päättynyt raahaus kiinnittää ikkunan puolikkaaseen ja yläreunaan päättynyt suurentaa sen), `minimize`, `maximize` (myös kaksoisklikkaus), `close`.
  Ilman moduulin QML:ää tai latausvirheessä käytetään Qt:n omaa kehystä.
- **`iconpane`** (esimerkki [`spec/qml/iconpane.qml`](examples/pkdesktop/spec/qml/iconpane.qml)): työpöydän ja säiliöikkunoiden ikonipaneeli. QML piirtää ikonit, nimet, valinnan, valintakehyksen ja
  pudotuskorostuksen; isäntä laskee asettelun (kiinteät ja automaattiset paikat, rivitys, vieritys, virtualisointi) ja hoitaa syötteet (klikkaus, Ctrl/Shift, raahaus ja pudotus, tiedostojen
  pudotus, pitkä painallus, kehyksen veto, vieritys, valikot, näppäimet): ikonien widgetit ovat QML:n päällä läpinäkyvä syötekerros, joten käytös on sama kuin varapiirrossa. QML on läpinäkyvä
  (taustakuva tai paneelin väri tulee isännältä). `host.data`: `items` (näkyvät ikonit ±1 rivi: `key`, `x`, `y` asettelun koordinaateissa, `name`, `icon` data-URL; lista vaihtuu vain, kun
  joukko, nimi tai kuva muuttuu, ja `itemsNonce` kasvaa), `scrollY`, `scrollbar` (`visible`, `x`, `w`, `h`, `thumbY`, `thumbH`, `hover`, `pressed`: Qt-palkki hoitaa syötteen eli raahauksen, sivutuksen ja pyörän, QML piirtää palkin tämän mukaan), `selected` (`{avain: true}`), `dragActive`, `fileHover` (avain tai tyhjä), `band` (`active`, `x`, `y`, `w`, `h` paneelin
  koordinaateissa), `dropState` (`none`/`accept`/`deny`), `isRoot`, `onDark`, `colors` (`accent`, `drop_accept`, `drop_deny`, `desktop_text`, `panel_text`), `cellW`, `cellH`, `iconSize`;
  moduulin `data` yhdistyy. Näppäimistö: nuolet siirtävät kohdistusta (Shift laajentaa valintaa, ylös/alas liikkuu lähimpään ikoniin suunnassa), Home/End valitsevat ensimmäisen ja viimeisen, kirjoitus valitsee nimen alun mukaan (tauko yli 0,8 s aloittaa alusta, sama kirjain toistuvasti kiertää) ja kohde vieritetään näkyviin. Raahauksen haamu piirretään edelleen isännässä. QML ei lähetä tapahtumia. Ilman moduulin QML:ää tai latausvirheessä paneeli piirtää ikonit itse.
- **`statusbar`** (esimerkki [`spec/qml/statusbar.qml`](examples/pkdesktop/spec/qml/statusbar.qml)): säiliöikkunan tilarivi (olion `status`-teksti, esim. tilauksen yhteenveto). `host.data`: `text`, `colors` (`panel_bg`, `panel_text`,
  `field_border`, `accent`); moduulin `data` voi antaa `height` (oletus 26). Rivi piilotetaan, kun teksti on tyhjä; ilman QML:ää käytetään QLabelia. Testauksessa `@statusbar:<säiliön id>`.
- **`dragghost`** (esimerkki [`spec/qml/dragghost.qml`](examples/pkdesktop/spec/qml/dragghost.qml)): raahattavan ikonin haamu kaikkien ikkunoiden päällä. `host.data`: `icon` (data-URL), `name`, `count` (raahattavien lukumäärä; yli 1 näyttää
  merkin), `colors`, `cellW`, `cellH`, `iconSize`. Näkymä on läpinäkyvä eikä ota hiirtä; isäntä liikuttaa sitä. Ilman QML:ää haamu piirretään C++:lla.
- **`tooltip`** (esimerkki [`spec/qml/tooltip.qml`](examples/pkdesktop/spec/qml/tooltip.qml)): vihje ikonin yli viipyvän hiiren kohdalle. `host.data`: `text`, `colors` (`panel_bg`, `panel_text`, `field_border`). Näkymän koko on juuriolion koko;
  isäntä sijoittaa sen hiiren alle ruudun sisään ja piilottaa sen poistuttaessa, painettaessa ja 10 sekunnin jälkeen. Ilman QML:ää käytetään Qt:n vihjettä.
- **`wallpaper`** (esimerkki [`spec/qml/wallpaper.qml`](examples/pkdesktop/spec/qml/wallpaper.qml)): työpöydän taustakuva. `host.data.wallpaper`: `type` (`gradient`/`image`), `mode` (`fill`/`fit`/`center`/`tile`), `from`, `to`, `glows`
  (`x`, `y`, `radius`, `color`) ja `image` (data-URL; isäntä lukee tiedoston teeman hakukansioista). Päivittyy teeman vaihtuessa; ikkunat ja ikonit piirtyvät sen päälle. Ilman QML:ää isäntä piirtää taustan itse.
- **`dialog`** (esimerkki [`spec/qml/dialog.qml`](examples/pkdesktop/spec/qml/dialog.qml); sama tiedosto kuin PKDesktopin omissa ikkunoissa): isännän `message_box`- ja `prompt`-komentojen ikkuna (kehyksetön, ei-modaali, keskitetty).
  `host.data`: `title`, `text`, `kind`, `input`, `initial`, `buttons` (`id`, `label` kielipaketista), `defaultId`, `cancelId`, `colors`. Vastaus `answer {button, value}` muuttuu `message_box_result`- tai
  `prompt_result`-tapahtumaksi; Esc on peruutus ja Enter oletuspainike. Ilman QML:ää käytetään QMessageBoxia ja QInputDialogia. Testauksessa `@dialog`; `debug_answer_box` ja `debug_answer_prompt` vastaavat myös näihin.
- Testaus: `debug_qml*`-komennoissa `window_id` `@taskbar`, `@startmenu` tai `@rename` (avoin nimen muokkain) `@wallpaper`, `@dialog`, `@dragghost`, `@tooltip` (avoimet näkymät), `@statusbar:<säiliön id>`, `@iconpane` (työpöydän paneeli) tai `@iconpane:<säiliön id>`, `@frame` (aktiivisen ikkunan otsikkopalkki) tai `@frame:<otsikko>`, `@contextmenu` (avoin kontekstivalikko; `debug_popup` listaa sen rivit) tai `@newname` (avoin nimikysely; avataan `debug_background_menu_click`illä, kun `dialog` on tosi). Testi: `host/tests/test_taskbar.py`. Java: `HostUi.setShellQml`, `ShellUi`.

**Virheet:** QML:n lataus- ja ajonaikaiset virheet (varoitukset mukaan lukien) lähetetään sille moduulille, jonka QML on voimassa, tapahtumana `shell_qml_error` (`target`, `message`), enintään 20 kertaa kohdetta kohden. Isäntä toimii silti varavaihtoehdolla, joten ilman tätä tapahtumaa virhe jäisi huomaamatta. Java: `HostUi.onShellQmlError`. Testi: `host/tests/test_shellqml.py`.

### 13.7 Ilmoitusalue (system tray)

Isäntä toteuttaa ilmoitusalueen kahdella tavalla; kuvakkeet piirtää tehtäväpalkin QML ([`spec/qml/taskbar.qml`](examples/pkdesktop/spec/qml/taskbar.qml)), isäntä hoitaa vain väylät:

- **StatusNotifierItem (D-Bus, istuntobussi)** – nykyaikaiset ohjelmat. Isäntä on `org.kde.StatusNotifierWatcher` ja -host, jos kukaan muu ei ole (muuten asiakas: se liittyy olemassa olevan watcherin isännäksi ja
  näyttää sen kuvakkeet). Jokaisen kuvakkeen `Id`, `Title`, `Status`, `IconName`/`IconPixmap` (+ `IconThemePath`), `AttentionIconName`, `ToolTip`, `Menu` ja `ItemIsMenu` luetaan, ja
  muutossignaalit (`NewIcon`, `NewTitle`, `NewStatus`, `NewToolTip`, …) päivittävät ne; `Passive` piilottaa kuvakkeen, `NeedsAttention` korostaa sen; vihje on `ToolTip`in otsikko ja teksti (HTML-merkinnät poistetaan) ja `OverlayIconName`/`OverlayIconPixmap` piirretään kuvakkeen oikeaan alakulmaan. Kuvake katoaa, kun ohjelma poistuu väylältä.
  Vasen painike kutsuu `Activate(x, y)`, keskipainike `SecondaryActivate`, pyörä ja vaakapyörä `Scroll` (`vertical`/`horizontal`) ja oikea painike valikon: `com.canonical.dbusmenu`-valikko (`GetLayout`, `AboutToShow`, `Event … "clicked"`)
  näytetään isännän kontekstivalikkona (`contextmenu`-QML, luku 13.6; kuvakkeet `icon-data`/`icon-name`, pikanäppäimet `shortcut`, valinta- ja radiomerkit `toggle-type`/`toggle-state`; `LayoutUpdated` hakee avoimen valikon uudelleen), muuten kutsutaan ohjelman `ContextMenu(x, y)`. Kohteen `ItemIsMenu` avaa valikon myös vasemmalla painikkeella.
- **XEmbed (`_NET_SYSTEM_TRAY_S0`)** – vanhat ohjelmat (Wine, GTK2, Qt4). Vaatii X11-ikkunanhallinnan. Isäntä ottaa valinnan (jos toinen tray-hallinta ei ole jo olemassa), lähettää `MANAGER`-ilmoituksen,
  ottaa `_NET_SYSTEM_TRAY_OPCODE`-telakointipyynnöt vastaan, upottaa kuvakkeen 24×24-kokoisena natiiviin widgettiin tehtäväpalkin päälle (`XEMBED_EMBEDDED_NOTIFY`, `_XEMBED_INFO`) ja poistaa sen katoamisen myötä.

`taskbar`-QML:n `host.data.tray` on lista `{id, appId, category, title, tip, icon (data-URL), status, hasMenu}`, järjestettynä luokan mukaan (`ApplicationStatus`, `Communications`, `SystemServices`, `Hardware`, muut; ryhmän sisällä rekisteröintijärjestys); XEmbed-kuvakkeilla lisäksi `embed: true` (ei kuvaa: paikka). QML lähettää tapahtumat
`tray {id, button: "left"|"right"|"middle"|"scroll"|"hscroll", x, y, delta}` (x, y = kuvakkeen vasen alakulma palkin koordinaateissa) ja XEmbed-paikan `trayGeometry {id, x, y, w, h}`.
Moduuli voi piilottaa kuvakkeita ja asettaa järjestyksen `taskbar`-datalla: `trayHidden` (lista `appId`-tunnuksia) ja `trayOrder` (`appId`-lista, jonka kuvakkeet tulevat ensin; loput perään). Näppäimistö: kuvakkeet ovat Tab-järjestyksessä, Enter/Väli aktivoi, Menu tai Shift+F10 avaa valikon ja ←/→ siirtää kohdistuksen kuvakkeiden välillä.
Ilman moduulin `taskbar`-QML:ää kuvakkeet näkyvät widget-varapalkissa painikkeina (vasen, keski ja oikea painike sekä pyörä toimivat samoin); XEmbed-kuvakkeet vaativat QML-palkin. **ARGB-kuvakkeet:** jos X-palvelimessa on Composite- ja Damage-laajennukset, isäntä ilmoittaa 32-bittisen visuaalin (`_NET_SYSTEM_TRAY_VISUAL`) ja piirtää alfakanavalliset kuvakkeet
(ikkuna ohjataan manuaalisesti, sisältö haetaan Damage-tapahtumista ja piirretään palkin taustaa vasten); muuten kuvakkeet ovat tavallisia 24-bittisiä.

Valinnat: `--no-tray` tai ympäristömuuttuja `QONDUIT_TRAY=0` ottaa koko ilmoitusalueen pois (testit käyttävät sitä oletuksena, jottei isäntä liity käyttäjän istuntoon). Testaus: `debug_tray` palauttaa
`{running, mode: "watcher" | "client", items}`, `debug_tray_click` (`id`, `button`, `delta`) kulkee saman reitin kuin palkin painike; kuvakkeen QML-kohteet ovat `tray:<id>` ja `tray:x<xid>` (`click`, `rightClick`, `middleClick`). Testit: `host/tests/test_tray.py` (oma dbus-daemon,
python3-gi-simulaatiot) ja `host/tests/test_xembed.py` (Xephyr, python3-xcffib).

## 14. Ikkunan valikko ja ikkunakäskyt (versio 2.13, laajennus 2.14)

Oikea hiiren painike tehtäväpalkin ikkunapainikkeessa **tai ikkunan otsikkopalkissa** (2.14) avaa valikon, jossa on ikkunaa koskevia käskyjä (sulje, pakota sulkeminen, pienennä, suurenna, siirrä, pidä päällimmäisenä…). Noudattaen periaatetta ”isäntä on tyhmä” **valikon sisällön päättää moduuli**: isäntä
ilmoittaa klikkauksesta, näyttää moduulin lähettämän valikon ja suorittaa moduulin antamat käskyt. Ilman tilaajaa isäntä näyttää oman vähimmäisvalikon (*Pienennä*/*Palauta*, *Suurenna*, *Sulje*; tekstit kielipaketin avaimista
`window.minimize`, `window.restore`, `window.maximize`, `window.above` ja `window.close`; *Pidä päällimmäisenä* on valintamerkillinen), joten oikea painike toimii myös yksinään.

Ikkunaa tunnistaa `task_id`: pysyvä kokonaisluku, jonka isäntä antaa ikkunalle sen luontihetkellä (ei tehtäväpalkin rivin järjestysnumero). Se koskee sekä moduulien omia ikkunoita että muiden ohjelmien (X11) ikkunoita.

| Viesti | Suunta | Kentät |
|---|---|---|
| `task_menu_subscribe` / `task_menu_unsubscribe` (`action`) | moduuli → isäntä | ei kenttiä. Tilaaja saa `task_menu_request`-tapahtumat; jos tilaajia on useita, uusin saa pyynnön. Tilaus päättyy yhteyden katketessa |
| `task_menu_request` (`event`) | isäntä → tilaaja | `task_id`, `title`, `minimized`, `maximized`, `active`, `above` (2.14), `owner` (`module` tai `x11`), `x`, `y` (valikon paikka, kuoren globaalit koordinaatit), X11-ikkunalle lisäksi `xid`, `workspace` (-1 = kaikki) ja `sticky` (2.14; `workspace` = -1) |
| `popup_menu` (`action`) | moduuli → isäntä | `menu` (`"task"`), `ref` (`task_id`), `items` (luvun 10.1 muoto; alivalikot sallittu), `x`?, `y`? (puuttuessaan viimeisen pyynnön paikka) |
| `menu_action` (`event`) | isäntä → moduuli | `menu` (`"task"`), `ref` (`task_id`), `id` (valittu kohta). Vain kohdat, joilla on `id`, lähettävät tapahtuman |
| `task_command` (`action`) | moduuli → isäntä | `task_id`, `command`, lisäksi komennon kentät: `workspace`, `on`, `dx`, `dy`, `dw`, `dh` |

**Käskyt** (`command`): `activate` (palauttaa pienennetyn ja aktivoi), `close` (kuten otsikkopalkin sulku), `minimize`, `restore` (palauttaa pienennetyn tai purkaa suurennuksen), `maximize` (täyttää näytön työalueen, jolla ikkuna on),
`snap_left` ja `snap_right` (näytön vasen tai oikea puolikas; purkaa suurennuksen ja palauttaa pienennetyn) sekä `to_workspace` (`workspace`: 0 alkaen tai -1 = kaikki; vain muiden ohjelmien ikkunoille, luku 12.6).
Versiossa 2.14 lisättiin:

| `command` | Kentät | Vaikutus |
|---|---|---|
| `above` | `on`? | **Pidä päällimmäisenä**: ikkuna pysyy tavallisten ikkunoiden päällä (tehtäväpalkki on silti sen päällä), myös toista ikkunaa aktivoitaessa. `on` puuttuessaan vaihtaa tilaa. Ohjelman ikkunalle isäntä päivittää `_NET_WM_STATE_ABOVE`:n ja ohjelma voi pyytää samaa itse (`_NET_WM_STATE`-viesti tai alkutila); wm-kuvauksessa kenttä `above` ja tapahtuma `wm_window_above` (`xid`, `above`) |
| `sticky` | `on`? | **Kaikissa työtiloissa** (`workspace` -1) tai vain nykyisessä; `on` puuttuessaan vaihtaa tilaa. Vain muiden ohjelmien ikkunoille |
| `kill` | – | **Pakota sulkeminen**: `XKillClient` katkaisee ohjelman X-yhteyden, ja jos ohjelman prosessi (`_NET_WM_PID`) on 1,5 s kuluttua yhä olemassa, se lopetetaan SIGKILL:lla. Prosessiin ei kosketa, ellei `WM_CLIENT_MACHINE` ole tämä kone eikä tunniste ole järkevä (ei Qonduit itse tai sen vanhempi). Vain muiden ohjelmien ikkunoille; ohjelma ei saa tallentaa mitään, joten valikon pitää erottaa tämä *Sulje*-kohdasta |
| `move_by` | `dx`, `dy` | Siirtää ikkunaa. Otsikkopalkki jää aina tavoitettavaan paikkaan (ikkunaa ei voi viedä kokonaan työpöydältä pois). Suurennetulle tai pienennetylle ikkunalle `bad_command` |
| `resize_by` | `dw`, `dh` | Muuttaa kokoa; kehyksen vähimmäiskoko (140×80) ja ohjelman `WM_NORMAL_HINTS` rajaavat tuloksen. Suurennetulle tai pienennetylle ikkunalle `bad_command` |

Siirto ja koonmuutos käskyinä (eikä isäntään rakennettuna ”siirtotilana”) tekevät myös näppäimistöllä siirtämisestä moduulin asian: moduuli varaa nuolinäppäimet väliaikaisesti pikanäppäimiksi (`wm_set_keys`, luku 12.6) ja antaa `move_by`-käskyjä.

**Virheet** (`error`): `not_found` (tuntematon tai jo suljettu `task_id`), `bad_command` (tuntematon käsky; `to_workspace`, `sticky` tai `kill` moduulin omalle ikkunalle; virheellinen työtila; `move_by`/`resize_by` suurennetulle ikkunalle), `bad_menu` (virheellinen tai tyhjä valikko, kuten luku 10.1),
`bad_request` (puuttuva `task_id` tai `ref`, muu `menu` kuin `"task"`).

**Kulku:**

1. QML-palkin ikkunapainike (`taskbar.qml`, luku 13.6) lähettää isännälle tapahtuman `taskMenu` ja ikkunakehyksen otsikkopalkki (`windowframe.qml`) tapahtuman `menu`; varapalkissa sama tulee painikkeen kontekstivalikkopyynnöstä.
2. Isäntä lähettää tilaajalle `task_menu_request`in (tai näyttää vähimmäisvalikon, jos tilaajaa ei ole).
3. Moduuli vastaa `popup_menu`lla; isäntä piirtää valikon `contextmenu`-QML:llä (luku 13.6; ilman sitä QMenulla).
4. Valinnasta isäntä lähettää `menu_action`in, ja moduuli antaa `task_command`in.

Isäntä ei vastaa `popup_menu`un, jos valikko ei avaudu (esim. toinen ponnahdusvalikko avattiin välissä); moduulin ei pidä jäädä odottamaan sitä.
Testaus: `debug_task_menu` (`row`: tehtäväpalkin rivi 0 alkaen) kulkee saman reitin kuin oikea painike (virhe `not_found`, jos riviä ei ole); QML-palkissa painikkeen kohde `task:<rivi>` (`rightClick`). Otsikkopalkissa kohde `titlebar-menu` (`rightClick`, `window_id` `@frame` tai `@frame:<otsikko>`). Testit: `host/tests/test_taskmenu.py` ja `test_taskmenu_x11.py` (Xephyr).
