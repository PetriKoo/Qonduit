#pragma once

#include "Menus.h"

#include <QHash>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QPixmap>
#include <QPoint>
#include <QPointer>
#include <QString>
#include <QStringList>
#include <QVariantMap>
#include <QJsonValue>

#include <functional>
#include <optional>

class ClientConnection;
class QmlView;
class QDialog;
class ContainerView;
class ItemPane;
class FrameWindow;
class QTimer;
class QWidget;
class Shell;

/// Moduulin määrittelemä olion tyyppi (spec/host-protocol.md luku 7.2).
struct TypeDef {
    QString id;
    QString label;
    QString icon;
    bool container = false;
    bool creatable = false;
    bool acceptsFiles = false;   // ikonille voi pudottaa tiedostoja tiedostonhallinnasta (item_files_dropped)
    QStringList accepts;   // tyhjä = kaikki
    bool hasMenu = false;               // moduuli on määritellyt ikonin valikon (muuten oletus: Avaa, Poista)
    QList<MenuEntry> menu;              // ikonin valikko
    QList<MenuEntry> backgroundMenu;    // säiliön tyhjän kohdan omat kohdat (säiliötyypit)
};

/// Yksi olio työpöydällä. `key` on isännän sisäinen yksilöivä tunniste ("<client>:<id>").
struct SceneItem {
    QString key;
    QString id;           // moduulin oma tunniste
    QString parentKey;    // Scene::rootKey() tai säiliön key
    QString type;
    QString name;
    QString status;
    qint64 seq = 0;       // paikka vanhemman järjestyksessä (mitätöi vanhat järjestysmerkinnät siirrossa ja poistossa)
    QString tooltip;      // vihjeteksti (tyhjä = "tyyppi: nimi")
    QString icon;         // olion oma kuvake (moduulin määrittelemä tai tiedostonimi); tyhjä = tyypin kuvake
    ClientConnection* owner = nullptr;
    bool hasPos = false;
    bool hidden = false;  // ei näy missään paneelissa (esim. toisen näytön työpöytäsäiliö)
    QPoint pos;
};

/// Oliotyöpöydän tietomalli: tyypit, oliot ja säiliöiden sisältö. Ei tunne käyttöliittymää.
class Scene : public QObject {
    Q_OBJECT
public:
    static QString rootKey() { return QStringLiteral("desktop"); }
    static QString makeKey(ClientConnection* client, const QString& id);

    void defineType(ClientConnection* client, const TypeDef& def);
    const TypeDef* typeOf(ClientConnection* client, const QString& typeId) const;
    const TypeDef* typeOfItem(const SceneItem& item) const;
    QList<TypeDef> typesOf(ClientConnection* client) const;
    QList<ClientConnection*> typeOwners() const { return types_.keys(); }

    const SceneItem* find(const QString& key) const;
    const SceneItem* findById(ClientConnection* client, const QString& id) const;
    QStringList children(const QString& parentKey) const;
    int itemCount(ClientConnection* client) const;
    QList<SceneItem> itemsOf(ClientConnection* client) const;

    bool addItem(ClientConnection* client, const QString& id, const QString& parentId, const QString& type,
                 const QString& name, std::optional<QPoint> pos, QString* code, QString* error, const QString& icon = QString());
    bool removeItem(ClientConnection* client, const QString& id, QString* code, QString* error);
    bool moveItem(ClientConnection* client, const QString& id, const QString& parentId, std::optional<QPoint> pos,
                  bool changeParent, QString* code, QString* error);
    bool updateItem(ClientConnection* client, const QString& id, const QJsonObject& changes, QString* code, QString* error);
    void setTooltip(ClientConnection* client, const QString& id, const QString& text);
    void setHidden(ClientConnection* client, const QString& id, bool hidden);
    /// Säiliön oman moduulin olioiden järjestys: annetut ensin annetussa järjestyksessä (loput säilyttävät järjestyksensä niiden edellä); `autoLayout` poistaa kiinteät paikat.
    bool arrange(ClientConnection* client, const QString& parentId, const QStringList& ids, bool autoLayout, QString* code, QString* error);
    void removeAllOf(ClientConnection* client);

    /// Paikalliset pudotussäännöt: tyyppi hyväksytään, sama moduuli eikä sykliä.
    bool accepts(const QString& containerKey, const QString& itemKey) const;
    bool isSelfOrDescendant(const QString& ancestorKey, const QString& key) const;

signals:
    void childrenChanged(const QString& parentKey);
    void itemChanged(const QString& key);
    void itemRemoved(const QString& key);

private:
    bool resolveParent(ClientConnection* client, const QString& parentId, QString* parentKey, QString* code, QString* error) const;
    void removeRecursive(const QString& key);

    QHash<QString, SceneItem> items_;
    // vanhemman key -> lasten järjestys. Merkintä on voimassa vain, jos olio on vielä olemassa samassa vanhemmassa samalla
    // `seq`-arvolla: poisto ja siirto ovat siis O(1) ja lista siivotaan laiskasti (children()).
    struct OrderEntry {
        QString key;
        qint64 seq;
    };
    mutable QHash<QString, QList<OrderEntry>> order_;
    QHash<ClientConnection*, int> counts_;   // olioiden määrä moduulia kohden (itemCount ilman läpikäyntiä)
    qint64 nextSeq_ = 1;
    QHash<ClientConnection*, QHash<QString, TypeDef>> types_;
};

/// Mikä tyyppi voidaan luoda valikosta tiettyyn säiliöön.
struct Creatable {
    ClientConnection* client;
    TypeDef def;
};

/// Tyhjän kohdan valikon kohta: "Uusi <tyyppi>…" (luonti) tai moduulin oma kohta.
struct BackgroundItem {
    MenuEntry entry;
    bool create = false;
    ClientConnection* client = nullptr;
    QString typeId;   // luontikohdille
};

/// Yksi pudotettava olio ja sen paikka kohteessa.
struct DropItem {
    QString key;
    QPoint pos;
};

/// Oliotyöpöydän ohjain: yhdistää tietomallin, paneelit (ikonit ja säiliöikkunat) ja moduulit.
class ObjectDesktop : public QObject {
    Q_OBJECT
public:
    ObjectDesktop(Shell* shell, const QString& specDir, const QString& cacheDir, QObject* parent = nullptr);

    Scene* scene() { return &scene_; }
    ItemPane* rootPane() const { return rootPane_; }
    Shell* shell() const { return shell_; }

    // --- moduulin komennot (palauttavat false ja asettavat code/error virheessä) ---
    bool defineType(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    /// Moduulin oma kuvake (define_icon): kuvadata base64:nä, nimi on tyyppien ja olioiden `icon`-kenttien tunniste.
    bool defineIcon(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    /// Mistä olion kuvake tulee: module, file tai placeholder (testaus).
    QString iconSource(const SceneItem& item) const;
    bool addItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool removeItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool moveItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool updateItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool arrangeItems(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    /// Ikonikoon muutospyyntö (Ctrl+pyörä paneelilla): `icon_zoom`-tapahtuma moduuleille, joilla on tyyppejä.
    void requestZoom(int direction);
    void dropResult(ClientConnection* client, const QJsonObject& m);
    void clientGone(ClientConnection* client);

    // --- käyttöliittymän pyynnöt ---
    void openItem(const QString& key);
    void requestDrop(const QString& itemKey, const QString& targetKey, const QPoint& pos, bool copy);
    /// Usean olion pudotus: ensimmäinen on raahattu (ensisijainen) olio. Kaikkien pitää kelvata kohteelle; omistajittain yksi item_drop.
    void requestDrop(const QList<DropItem>& items, const QString& targetKey, bool copy);
    void requestDelete(const QString& key);
    void requestDelete(const QStringList& keys);
    /// Leikepöydän pikanäppäimet paneelilla: `clipboard_request` (op copy/cut: valitut oliot omistajittain; op paste: säiliö, jonka omistajalle pyyntö menee).
    void requestClipboard(const QString& op, const QStringList& keys, const QString& containerKey);
    /// Voiko olion ikonille pudottaa tiedostoja (tyypin `accepts_files`).
    bool acceptsFiles(const QString& key) const;
    /// Voiko säiliön (työpöydän tai säiliöikkunan) taustalle pudottaa tiedostoja tiedostonhallinnasta: säiliötyypin `accepts_files` tai työpöydällä moduulin `desktop_options`.
    bool acceptsBackgroundFiles(const QString& containerKey) const;
    /// Tiedostot pudotettiin säiliön taustalle (`background_files_dropped`).
    void sendBackgroundFilesDropped(const QString& containerKey, const QStringList& paths, const QPoint& pos);
    /// Moduuli ottaa vastaan tiedostoja työpöydän taustalle (`desktop_options`).
    void setDesktopFilesOwner(ClientConnection* client, bool on);
    bool hasDesktopFilesOwner(ClientConnection* client) const;
    /// Näyttö saa oman työpöydän: moduulin säiliö (`container_id`) näytetään näytön ikonipaneelina (päänäytöllä juuri). Tyhjä säiliö poistaa.
    bool setMonitorDesktop(ClientConnection* client, const QString& monitor, const QString& containerId, QString* code, QString* error);
    void removeMonitorDesktops(ClientConnection* client);
    /// Ulkoa (tiedostonhallinnasta) pudotetut tiedostot oliolle: item_files_dropped moduulille.
    void sendFilesDropped(const QString& key, const QStringList& paths);
    /// Nimen vaihtopyyntö moduulille (item_rename_request); nimi muuttuu vasta, kun moduuli vahvistaa item_updatella.
    void requestRename(const QString& key, const QString& name);
    /// Avaa nimen muokkauksen ikonin kohdalla (ikonin paneelissa).
    void beginRename(const QString& key);
    /// Säiliön paneeli (työpöytä tai avoin säiliöikkuna), tai null.
    ItemPane* paneFor(const QString& containerKey) const;
    QList<Creatable> creatableIn(const QString& containerKey) const;
    void createWithPrompt(const Creatable& what, const QString& containerKey, const QPoint& pos, QWidget* dialogParent);
    void sendCreateRequest(ClientConnection* client, const QString& parentId, const QString& type, const QString& name, const QPoint& pos);
    ItemPane* paneAt(const QPoint& globalPos) const;

    // --- valikot (protokolla luku 10) ---
    QList<MenuEntry> itemMenu(const QString& itemKey) const;
    void triggerItemMenu(const QString& itemKey, const MenuEntry& entry);
    QList<BackgroundItem> backgroundItems(const QString& containerKey) const;
    void triggerBackground(const QString& containerKey, const BackgroundItem& item, const QPoint& pos, QWidget* dialogParent, bool useDialog = true);
    void setDesktopMenu(ClientConnection* client, const QList<MenuEntry>& entries);
    QString iconPaneQml() const;
    QVariantMap iconPaneData() const;
    QList<ItemPane*> allPanes() const;
    /// Avoin kontekstivalikko QML:nä (testaus; null, jos ei ole).
    QmlView* contextMenuView() const { return contextMenu_; }
    /// Näyttää kontekstivalikon `globalPos`-kohdassa: moduulin QML ponnahdusikkunana (ei-modaali) tai varalla QMenu. Valinnasta kutsutaan `onTriggered(ref, entry)`,
    /// jossa `ref` on valittavan (Item-)kohdan järjestysnumero syvyyshaussa.
    void popupMenu(const QPoint& globalPos, const QList<MenuEntry>& entries, std::function<void(int, const MenuEntry&)> onTriggered);
    QmlView* nameDialogView() const;
    /// Peittävä QML-näkymä kuoren päällä (raahauksen haamu, vihje): läpinäkyvä, hiiri menee sen läpi. Palauttaa null, jos target-QML:ää ei ole tai se ei lataudu.
    /// `size` tyhjä = juuriolion koko.
    QmlView* createOverlay(const QString& target, const QVariantMap& data, const QSize& size = QSize());
    /// QML-vihje (target tooltip) hiiren kohdalle; palauttaa false, jos QML:ää ei ole (silloin Qt:n oma vihje).
    bool showTooltip(const QString& text, const QPoint& globalPos);
    void hideTooltip();
    /// Raahauksen haamu (target dragghost): kuvake, nimi ja lukumäärä; null, jos QML:ää ei ole.
    QmlView* createGhost(const QString& iconUrl, const QString& name, int count, const QSize& size);
    QmlView* ghostView() const { return ghostView_; }
    QmlView* tooltipView() const { return tooltipView_; }
    /// Testaus: säiliöikkunan tilarivin QML-näkymä (null, jos ikkuna ei ole auki tai tilarivi on varavaihtoehto).
    QmlView* statusView(const QString& containerKey) const;
    QString renameQml() const;
    QVariantMap renameData() const;
    /// Testaus: avoin nimen muokkaus QML-näkymänä.
    QmlView* renameView() const;
    QPixmap iconPixmap(const SceneItem& item, bool onDark);
    /// Olion kuvake PNG-data-URLina (QML-näkymille); välimuistissa.
    QString iconDataUrl(const SceneItem& item, bool onDark);
    void notify(const QString& text);

    // --- testaus ---
    QJsonObject debugScene() const;
    QStringList openContainers() const;

private:
    void closeWindowOf(const QString& key);
    QString idForTarget(const QString& key) const;
    QPixmap loadIcon(const QString& name, const QImage& custom, bool onDark, const QString& fallbackLetter);
    QImage customIcon(ClientConnection* owner, const QString& name) const;
    QString resolveIcon(const SceneItem& item, QString* name) const;
    struct CustomIcons {
        QHash<QString, QImage> images;
        qint64 bytes = 0;
    };
    QHash<ClientConnection*, CustomIcons> customIcons_;

    Shell* shell_;
    QString specDir_;
    QString cacheDir_;
    Scene scene_;
    ItemPane* rootPane_;
    QHash<QString, QPointer<FrameWindow>> windows_;
    struct MonitorDesktop {
        ClientConnection* owner = nullptr;
        QString containerKey;
        QPointer<ItemPane> pane;
    };
    QHash<QString, MonitorDesktop> monitorDesktops_;   // näytön nimi -> työpöytä
    struct Pending {
        QString itemKey;
        QPointer<QTimer> timer;
    };
    QHash<int, Pending> pending_;
    int nextDrop_ = 1;
    QHash<QString, QPixmap> iconCache_;
    QList<QPair<ClientConnection*, QList<MenuEntry>>> desktopMenus_;

    QPointer<QmlView> contextMenu_;
    QPointer<ClientConnection> desktopFilesOwner_;
    QPointer<QmlView> ghostView_;
    QPointer<QmlView> tooltipView_;
    QPointer<QDialog> nameDialog_;
};
