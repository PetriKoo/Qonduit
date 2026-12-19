#pragma once

#include <QHash>
#include <QJsonArray>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QMap>
#include <QMargins>
#include <QSize>
#include <QPointer>
#include <QStringList>
#include <QString>
#include <QImage>
#include <QSet>
#include <xcb/xcb.h>

class FrameWindow;
class QSocketNotifier;
class QWidget;
class Shell;

/// X11-ikkunanhallitsija: Qonduit ottaa muiden ohjelmien ikkunat haltuunsa ja näyttää ne työpöydän ikkunoina
/// (kehys, otsikko, raahaus, koonmuutos, tehtäväpalkki). Vain mekanismi: säännöt (sijoittelu, kehysten ulkoasu,
/// pikanäppäimet) tulevat myöhemmin moduuleilta. Wayland-istuntoa ei tueta.
/// WM_NORMAL_HINTS: koko-, askel- ja kuvasuhderajoitteet (asiakasalueen koko).
struct SizeHints {
    QSize minSize, maxSize, base, inc;
    bool userPos = false, progPos = false;   // USPosition / PPosition: ohjelma tai käyttäjä on määrännyt ikkunan paikan
    int minAspectNum = 0, minAspectDen = 0, maxAspectNum = 0, maxAspectDen = 0;
    /// Asettaa koon rajoihin: kuvasuhde, sitten kasvatusaskeleet (alaspäin pyöristäen, ei alle pienimmän) ja lopuksi rajat.
    QSize constrain(QSize s) const;
    /// Vain pienin ja suurin koko (säännöt ja moduulin komennot ovat ratkaisevia: askeleita ja kuvasuhdetta sovelletaan vain käyttäjän vetäessä kehyksestä).
    QSize clamp(QSize s) const {
        if (minSize.isValid()) s = s.expandedTo(minSize);
        if (maxSize.isValid()) s = s.boundedTo(maxSize);
        return s;
    }
    bool any() const { return minSize.isValid() || maxSize.isValid() || inc.isValid() || maxAspectDen > 0 || minAspectDen > 0; }
};

class WindowManager : public QObject {
    Q_OBJECT
public:
    explicit WindowManager(Shell* shell, QObject* parent = nullptr);
    ~WindowManager() override;

    /// Ryhtyy ikkunanhallitsijaksi. Palauttaa false (ja syyn), jos ympäristö ei ole X11 tai toinen hallitsija on käynnissä.
    bool start(QString* reason);
    bool active() const { return conn_ != nullptr; }

    /// Moduulin ikkunasäännöt (protokolla 12.3). Kerros per omistaja: uusin ensin, kerroksen sisällä järjestyksessä;
    /// jokaisen ominaisuuden määrää ensimmäinen sitä asettava osuva sääntö. Virheellinen lista hylätään kokonaan.
    bool setRules(QObject* owner, const QJsonArray& rules, QString* error);
    void removeRules(QObject* owner);

    /// Hallitut ikkunat (`wm_window_added`-tapahtumina kuvattuna) ja komennot (protokolla 12.2).
    QJsonArray windows() const;
    /// Työpöytäalue (ikkunoiden koordinaatisto): wm_area-tapahtuma.
    QJsonObject area() const { return areaEvent(); }
    bool moveResize(quint32 xid, const QJsonObject& geometry, QString* error);
    bool setState(quint32 xid, const QString& state, QString* error);
    bool activateWindow(quint32 xid);
    bool closeWindow(quint32 xid);

    /// Pikanäppäimet (protokolla 12.6): kerros per omistaja, uusin ensin. Palauttaa false (ja virheen), jos lista on virheellinen;
    /// `failed` saa niiden kohtien tunnukset, joiden näppäinyhdistelmä on jo toisen ohjelman käytössä.
    bool setKeys(QObject* owner, const QJsonArray& keys, QString* error, QStringList* failed);
    void removeKeys(QObject* owner);

    /// Työtilat (protokolla 12.7).
    bool setWorkspaces(int count, const QStringList& names, QString* error);
    bool switchWorkspace(int index);
    bool moveToWorkspace(quint32 xid, int workspace, QString* error);
    /// Hallitun ikkunan X-tunnus kehyksestä (0, jos kehys ei ole muun ohjelman ikkuna) ja ikkunan työtila (-1 = kaikki, -2 = ei hallittu).
    quint32 xidOf(FrameWindow* sub) const;
    int currentWorkspace() const { return wsCurrent_; }
    /// "Aina päällimmäisenä" muuttui (Shell::setWindowAbove): päivittää _NET_WM_STATE:n ja ilmoittaa tilaajille.
    void noteAbove(FrameWindow* sub, bool on);
    /// Pakotettu sulkeminen: katkaisee ohjelman X-yhteyden (XKillClient) ja lopettaa sen prosessin (SIGKILL), jos se on yhä hengissä; virhe, jos ikkunaa ei löydy.
    bool killWindow(quint32 xid, QString* error);
    int workspaceOf(quint32 xid) const;
    QJsonObject workspaceEvent() const;

    /// Telakoiden (_NET_WM_STRUT[_PARTIAL]) varaamat reunat: työpöytä ja tehtäväpalkki väistävät niitä.
    QMargins struts() const { return struts_; }

    /// Ilmoitusalue (XEmbed, _NET_SYSTEM_TRAY_S0): ottaa kuvakeikkunat vastaan ja upottaa ne isännän widgetteihin. Palauttaa false, jos toinen tray-hallinta on jo olemassa.
    bool startTray();
    bool trayActive() const { return trayMgr_ != 0; }
    /// Upottaa kuvakkeen (X-ikkunan tunnus) annettuun natiiviin vanhempaan (`parentWinId`) `size`×`size`-kokoisena.
    void embedTrayIcon(quint32 icon, quint32 parentWinId, int size);
    /// Vapauttaa kuvakkeen takaisin juureen (ennen upotuswidgetin tuhoamista).
    void releaseTrayIcon(quint32 icon);
    QString trayIconTitle(quint32 icon) const;
    /// Kuvakkeella on alfakanava (32-bittinen ARGB-ikkuna): sen sisältö haetaan Composite/Damage-laajennuksilla ja piirretään isännän widgettiin alfa huomioiden.
    bool trayIconIsArgb(quint32 icon) const { return argbIcons_.contains(icon); }

    // --- testaus ---
    QJsonArray debugWindows() const;
    bool debugClose(quint32 xid);
    bool debugActivate(quint32 xid);

signals:
    /// Pikanäppäin painettu: omistaja ja kohdan tunnus.
    void keyPressed(QObject* owner, const QString& id);
    /// Ikkunatapahtuma tilaajille: wm_window_added / removed / changed / activated / state.
    void wmEvent(const QJsonObject& event);
    /// XEmbed-kuvake pyysi telakointia / katosi.
    void trayIconDocked(quint32 icon);
    void trayIconGone(quint32 icon);
    /// ARGB-kuvakkeen uusi sisältö (Damage-tapahtuman jälkeen).
    void trayIconImage(quint32 icon, const QImage& image);

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    struct Rule {
        QString cls, titleContains, type;   // ehdot (tyhjä = ei ehtoa)
        QString place, state;                // tyhjä = ei aseteta
        bool hasPos = false;
        int x = 0, y = 0;
        int width = -1, height = -1;         // -1 = ei aseteta
        int decorated = -1, taskbar = -1;    // -1 = ei aseteta
        int workspace = -2;                  // -2 = ei aseteta, -1 = kaikki työtilat
    };
    struct Layer {
        QObject* owner;
        QList<Rule> rules;
    };
    struct Effective {
        QString place, state;
        bool hasPos = false;
        int x = 0, y = 0, width = -1, height = -1;
        bool decorated = true, taskbar = true;
        int workspace = -2;
    };
    struct KeyBinding {
        QString id;
        uint16_t mods = 0;
        uint32_t sym = 0;
        QList<xcb_keycode_t> codes;
    };
    struct KeyLayer {
        QObject* owner;
        QList<KeyBinding> binds;
    };

    struct Managed {
        xcb_window_t win = 0;
        QString wmInstance;
        QString type = "normal";   // normal | dialog
        int workspace = 0;         // -1 = kaikissa työtiloissa
        bool wsHidden = false;     // piilossa, koska ikkuna on toisessa työtilassa
        QString hiddenState = "normal";
        QString lastState = "normal";
        QPointer<FrameWindow> sub;
        QPointer<QWidget> container;
        QString title;
        QString wmClass;
        bool deleteSupported = false;
        bool takeFocus = false;
        bool grabbed = false;
        bool closing = false;
        bool fullscreen = false;     // _NET_WM_STATE_FULLSCREEN: täyttää koko ruudun (tehtäväpalkki piilossa)
        SizeHints hints;             // WM_NORMAL_HINTS (asiakasalueen koko)
        uint32_t extents[4] = {0, 0, 0, 0};   // viimeksi julkaistu _NET_FRAME_EXTENTS
        bool extentsSet = false;
        qint64 managedAtMs = 0;           // hallintaan ottamisen hetki (koon seuranta odottaa asettelun valmistumista)
    };

    void drain();
    void releaseAll();
    bool releasing_ = false;
    void handle(xcb_generic_event_t* ev);
    void onMapRequest(xcb_window_t win);
    void onSyntheticUnmap(xcb_window_t win);
    void onConfigureRequest(xcb_configure_request_event_t* ev);
    void onProperty(xcb_window_t win, xcb_atom_t atom);
    void onClientMessage(xcb_client_message_event_t* ev);
    void onButtonPress(xcb_window_t win, xcb_timestamp_t time);

    void manage(xcb_window_t win);
    void unmanage(xcb_window_t win, bool alive);
    void requestClose(xcb_window_t win);
    void activate(xcb_window_t win);
    void subActivated(FrameWindow* sub);
    void setFocus(xcb_window_t win);
    void grabButtons(Managed& m, bool grab);
    void publishClientList();
    void adoptExisting();
    void sendConfigureNotify(const Managed& m);
    void kickRepaint(xcb_window_t win);
    void forceRepaintIfBlack(xcb_window_t win);
    void shapeFromAlpha(xcb_window_t win);
    void fitClient(xcb_window_t win, const QSize& want);
    void scheduleClientSizeCheck(xcb_window_t win);
    void scheduleConfigureNotify(xcb_window_t win);
    void publishFrameExtents(const Managed& m);
    // Väliaikainen vianetsintäloki (WmTrace.h): ikkunanhallinnan ja ohjelmien keskustelu
    void traceEvent(xcb_generic_event_t* ev);
    void traceState(xcb_window_t win, const char* when);
    void dumpBlankJava(xcb_window_t win);
    QString atomName(xcb_atom_t atom);
    QString winLabel(xcb_window_t win);
    QHash<xcb_atom_t, QString> atomNames_;
    uint32_t lastExtents_[4] = {4, 4, 34, 4};   // viimeksi julkaistut kehyksen reunat: vastaus _NET_REQUEST_FRAME_EXTENTS-pyyntöön ennen kuin ikkunaa on otettu hallintaan
    std::set<xcb_window_t> pendingConfigure_;
    std::set<xcb_window_t> pendingSizeCheck_;
    Effective effective(const Managed& m) const;
    QJsonObject describe(const Managed& m) const;
    QRect areaRect() const;
    QJsonObject areaEvent() const;
    QPoint clientOffset(const Managed& m) const;
    void watchState(const Managed& m);
    void applyWorkspace(Managed& m);
    void onKeyPress(uint8_t code, uint16_t state);
    void regrabKeys(const QObject* reportFor, QStringList* failed);
    QList<xcb_keycode_t> keycodesFor(uint32_t sym);
    void publishWorkspaces();
    QString stateOf(const Managed& m) const;

    xcb_atom_t atom(const char* name);
    QByteArray property(xcb_window_t win, xcb_atom_t prop, xcb_atom_t type, uint32_t longs = 1024) const;
    QString readTitle(xcb_window_t win) const;
    QList<xcb_atom_t> atomList(xcb_window_t win, xcb_atom_t prop) const;
    bool isOwn(xcb_window_t win) const;
    Managed* find(xcb_window_t win);
    Managed* findBySub(FrameWindow* sub);

    Shell* shell_;
    xcb_connection_t* conn_ = nullptr;
    xcb_window_t root_ = 0;
    xcb_window_t check_ = 0;
    QSocketNotifier* notifier_ = nullptr;
    QHash<xcb_window_t, Managed> managed_;
    QList<Layer> layers_;
    QList<KeyLayer> keyLayers_;
    int wsCount_ = 1;
    int wsCurrent_ = 0;
    QStringList wsNames_;
    QMap<int, xcb_window_t> wsLastActive_;
    xcb_window_t lastActive_ = 0;
    QList<xcb_window_t> order_;   // _NET_CLIENT_LIST: hallintaan otettujen järjestys

    struct Atoms {
        xcb_atom_t protocols, deleteWindow, takeFocus, wmState, netWmName, utf8, netWmPid, supported, supportingCheck,
            clientList, activeWindow, closeWindow, numberOfDesktops, currentDesktop, windowType, typeDock, typeDesktop,
            wmChangeState, typeDialog, typeSplash, typeNotification, netWmDesktop, strutPartial, strut, workarea, traySel, trayOpcode, manager, xembed, xembedInfo, trayOrientation, netWmState, stateAbove, stateFullscreen, stateDemands, stateMaxVert, stateMaxHorz, frameExtents, requestFrameExtents;
    } a_{};
    void setUrgent(Managed& m, bool on);
    void updateStruts();
    void setupComposite();
    void grabIconImage(xcb_window_t icon);
    bool compositeOk_ = false;
    QSet<xcb_window_t> argbIcons_;
    QHash<xcb_window_t, uint32_t> damages_;
    uint8_t damageBase_ = 0;
    uint32_t argbVisual_ = 0;
    void setFullscreen(Managed& m, bool on);
    void updateFullscreenMode();
    void publishNetState(const Managed& m);
    /// Lukee WM_NORMAL_HINTS-rajat; palauttaa true, jos ominaisuudessa on pienin tai suurin koko (Qt kirjoittaa upotetun ikkunan vihjeet itse uudelleen ilman niitä).
    bool readHints(xcb_window_t win, SizeHints* hints) const;
    void applyHints(Managed& m);
    QList<xcb_window_t> docks_;
    QMargins struts_;
    xcb_window_t trayMgr_ = 0;
    QList<xcb_window_t> trayIcons_;
};
