#pragma once

#include "Menus.h"

#include <QFont>
#include <QHash>
#include <QJsonArray>
#include <QIcon>
#include <QJsonObject>
#include <QMdiArea>
#include <QPixmap>
#include <QPointer>
#include <QString>
#include <QVariantAnimation>
#include <QVariantList>
#include <QVariantMap>
#include <functional>
#include <QWidget>

class ClientConnection;
class ScreenWidget;
class ObjectDesktop;
class WindowManager;
class QmlView;
class TrayHost;
class QHBoxLayout;
class QLabel;
class FrameWindow;
class FrameRegistry;
class QPushButton;
class QTimer;

/// Yhden näytön alue työpöydällä (viewportin koordinaatit): `rect` koko näyttö, `work` työalue (päänäytöllä ilman tehtäväpalkkia).
struct DesktopArea {
    QString name;
    QRect rect;
    QRect work;
    bool primary = false;
};

/// Työpöytä: MDI-alue, jonka taustalla on taustakuva (tumma liukuväri ja värihehkut). Usealla näytöllä jokaisella näytöllä on oma taustakuva
/// ja oma ikonipaneeli: päänäytöllä juuripaneeli (`setBackdrop`), muilla näytöillä moduulin valitsema säiliö (`setMonitorPane`).
class Desktop : public QMdiArea {
    Q_OBJECT
public:
    explicit Desktop(QWidget* parent = nullptr);

signals:
    void areaResized();

public:
    /// Näyttöjen alueet (tyhjä = yksi näyttö, koko viewport). Päivittää taustakuvat ja ikonipaneelit.
    void setAreas(const QList<DesktopArea>& areas);
    const QList<DesktopArea>& areas() const { return areas_; }
    /// Näytön oma ikonipaneeli (ei päänäytölle); null poistaa.
    void setMonitorPane(const QString& monitorName, QWidget* pane);

    /// Läpinäkyvä taustaelementti (työpöydän ikonipaneeli), joka pysyy ikkunoiden alla.
    void setBackdrop(QWidget* widget);
    /// Moduulin QML piirtää taustakuvan (target wallpaper): liukuväri hehkuineen tai kuva teeman mukaan; ilman sitä isäntä piirtää sen itse.
    void applyWallpaperQml();
    QmlView* wallpaperView() const { return walls_.isEmpty() ? nullptr : walls_.first(); }

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

private:
    QHash<QSize, QPixmap> caches_;
    QWidget* backdrop_ = nullptr;
    QList<DesktopArea> areas_;
    QHash<QString, QPointer<QWidget>> monitorPanes_;
    QList<QmlView*> walls_;   // yksi taustakuvanäkymä näyttöä kohden
    QString wallSource_;
    void pushWallpaper();
    void layoutAreas();
    void dropWalls();
};

/// Taustakuva (tumma liukuväri ja värihehkut) annetun kokoiseksi.
QPixmap makeWallpaper(const QSize& size);

/// Aloitusruutu: logo mustalla taustalla häivytetään näkyviin ja pois. Klikkaus tai näppäin ohittaa.
class Splash : public QWidget {
    Q_OBJECT
public:
    Splash(const QPixmap& image, int fadeInMs, int holdMs, int fadeOutMs, QWidget* parent);
    void start();

signals:
    void finished();

protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void keyPressEvent(QKeyEvent* event) override;

private:
    void finish();

    QPixmap image_;
    QVariantAnimation anim_;
    qreal opacity_ = 0;
    bool done_ = false;
};

/// Tehtäväpalkki: Käynnistä-valikko, auki olevat ikkunat, ilmoitusalue ja kello.
class TaskBar : public QWidget {
    Q_OBJECT
public:
    TaskBar(Desktop* desktop, FrameRegistry* frames, const QString& socketPath, const QPixmap& mark, const QString& specDir, QWidget* parent = nullptr);

    void notify(const QString& text);
    void scheduleRebuild();
    /// Lataa Käynnistä-valikon QML:n muistiin etukäteen (näkymätön, ruudun ulkopuolella).
    void prewarmStartMenu();
    /// Työtilat: painikkeet tehtäväpalkissa (piilossa, kun työtiloja on vain yksi).
    void setWorkspaces(int count, int current, const QStringList& names);
    QJsonObject debugInfo() const;

    /// Moduulin määrittelemä Käynnistä-valikon osa (korvaa saman omistajan aiemman). Tyhjä lista poistaa osan.
    void setStartMenu(QObject* owner, const QList<MenuEntry>& entries);
    void removeStartMenu(QObject* owner);
    QJsonArray startMenuJson() const;
    /// Testaus: "taskbar" (palkin QML-näkymä) tai "startmenu" (avoin Käynnistä-valikko); null, jos kohdetta ei ole.
    bool debugTriggerStart(const QString& id);
    /// Testaus: oikea painike tehtäväpalkin riviin `row` (0 alkaen; QML-palkki ja varapalkki); false, jos riviä ei ole.
    bool debugTaskMenu(int row);
    QmlView* debugQml(const QString& which) const;
    /// ShellQml-varaston `taskbar`-kohde muuttui: QML-palkki luodaan, ladataan uudelleen tai poistetaan.
    void syncQml();
    /// Koko ruudun ikkuna: palkki piiloon teeman lipusta riippumatta.
    void setHiddenForFullscreen(bool on);
    /// Ilmoitusalueen kuvakkeet QML-palkille (TrayHost::model).
    void setTray(const QVariantList& model);
    /// XEmbed-kuvake: palauttaa widgetin, johon ikkuna upotetaan; paikan antaa QML (setEmbedGeometry).
    QWidget* addEmbed(quint32 icon, const QString& title, bool argb = false);
    /// ARGB-kuvakkeen uusi sisältö (Composite/Damage): widget piirtää sen palkin taustaa vasten alfa huomioiden.
    void setEmbedImage(quint32 icon, const QImage& image);
    QWidget* embedWidget(quint32 icon) const { return embeds_.value(icon); }
    void removeEmbed(quint32 icon);
    void setEmbedGeometry(quint32 icon, const QRect& rect);

signals:
    void trayRequested(int id, const QString& button, const QPoint& globalPos, int delta);
    void workspaceRequested(int index);
    void shutdownRequested();
    void startMenuTriggered(QObject* owner, const QString& id);
    /// Oikea painike (tai kontekstivalikkopyyntö) ikkunapainikkeessa: ikkuna ja valikon paikka (globaali).
    void taskMenuRequested(FrameWindow* sub, const QPoint& globalPos);
    /// QML-palkin tuntematon tapahtuma (isäntä ei käsittele itse): kulkee moduulille.
    void qmlEventForwarded(const QString& name, const QJsonValue& value);

private:
    void rebuild();
    void toggle(FrameWindow* sub);
    void showStartMenu();
    void applyTheme();
    void updateClock();
    void activateStart(QObject* owner, const MenuEntry& entry);
    void pushData();
    void pushTasks();
    void pushWorkspaces();
    QVariantList startModel(QList<std::function<void()>>* actions);
    void showQmlStartMenu(int buttonX, bool warmup = false);
    void showWidgetStartMenu();

    struct Section {
        QPointer<QObject> owner;
        QList<MenuEntry> entries;
    };
    QList<Section> startSections_;

    Desktop* desktop_;
    FrameRegistry* frames_;
    QString socketPath_;
    QPushButton* start_;
    QWidget* tasks_;
    QWidget* ws_;
    QHBoxLayout* wsLayout_;
    int wsCount_ = 1;
    QHBoxLayout* tasksLayout_;
    QLabel* notice_;
    QLabel* clock_;
    QTimer* rebuildTimer_;
    QTimer* noticeTimer_;

    // QML-tehtäväpalkki (spec/qml/taskbar.qml); puuttuessaan käytetään yllä olevia widgettejä
    QmlView* qml_ = nullptr;
    QPointer<QmlView> startPopup_;
    QList<QPointer<FrameWindow>> taskSubs_;
    QString noticeText_;
    QString specDir_;
    QString markUrl_;
    QWidget* trayBox_ = nullptr;   // varapalkin ilmoitusalue (StatusNotifier-kuvakkeet painikkeina)
    void rebuildTrayButtons();
    QHash<quint32, QPointer<QWidget>> embeds_;
    QHash<quint32, QString> embedTitles_;
    void pushTray();
    QVariantList trayModel_;
    int trayNonce_ = 0;
    int tasksNonce_ = 0;
    int wsNonce_ = 0;
    int wsCurrent_ = 0;
    QStringList wsNames_;
    QString qmlSource_;
    bool fsHidden_ = false;
};

/// Koko ruudun kuori: työpöytä, tehtäväpalkki ja aloitusruutu.
class Shell : public QWidget {
    Q_OBJECT
public:
    Shell(const QString& socketPath, const QString& specDir, const QString& cacheDir, bool showSplash, QWidget* parent = nullptr);

    ObjectDesktop* objects() const { return objects_; }
    Desktop* desktop() const { return desktop_; }
    /// Ikkunoiden luettelo ja aktiivinen ikkuna.
    FrameRegistry* frames() const { return frames_; }
    /// Ikkunanhallitsija (null, jos ei käytössä); omistus pysyy kutsujalla.
    WindowManager* windowManager() const { return wm_; }
    void setWindowManager(WindowManager* wm);
    /// Näytöt: usealla näytöllä jokaisella on oma työpöytä (taustakuva ja ikonipaneeli) ja tehtäväpalkki on vain päänäytöllä. Kutsutaan, kun näytöt tai päänäyttö muuttuvat.
    void applyMonitors();
    /// Esilataus käynnistyksessä: luo asioita, jotka kylmänä kestävät sekunnin (ikkunakehys, Käynnistä-valikko), jotta ensimmäinenkin
    /// ikkuna tai valikon avaus on nopea. Ohjelmat (esim. Java) luovuttavat odottamasta hidasta kehystä. Lisää uudet esilatausasiat tänne.
    void prewarm();
    /// Yhdistää kuoren kaikkiin näyttöihin (kokoruutu ilman `--windowed`-valintaa).
    void setSpanMonitors(bool on) { spanMonitors_ = on; }
    /// Päänäytön työalue kuoren globaaleissa koordinaateissa (ilman tehtäväpalkkia): ikkunoiden oletuspaikka, valintaikkunoiden keskipiste.
    QRect primaryWorkRect() const;
    bool multiMonitor() const { return multi_; }
    /// Valintaikkunoiden keskipiste (globaali): päänäytön työalueen keskikohta, jos `parent` kuuluu kuoreen; muuten `parent`in keskikohta.
    static QPoint dialogCenter(QWidget* parent);
    /// `monitors`-tapahtuma moduuleille: näytöt (name, x, y, width, height, primary) ja päänäytön nimi.
    QJsonObject monitorsEvent() const;
    /// Telakoiden varaamat reunat (strut): kuoren sisältö väistää niitä.
    void setScreenMargins(const QMargins& m);
    /// Koko ruudun ikkuna aktiivisena: tehtäväpalkki piiloon ja telakoiden reunavaraukset ohitetaan.
    void setFullscreenMode(bool on);
    bool fullscreenMode() const { return fullscreenMode_; }

    /// Lisää ikkunan työpöydälle ja palauttaa sen.
    /// `decorated` epätosi = ei kehystä eikä otsikkopalkkia; `taskbar` epätosi = ei painiketta tehtäväpalkissa.
    FrameWindow* addWindow(QWidget* content, const QString& title, const QSize& size, bool decorated = true, bool taskbar = true, bool foreign = false, bool activate = true, bool show = true);
    void notify(const QString& text);
    void refreshTaskbar() { taskBar_->scheduleRebuild(); }
    void setWorkspaces(int count, int current, const QStringList& names) { taskBar_->setWorkspaces(count, current, names); }

    /// Käynnistää aloitusruudun (kutsutaan, kun kuori on näytetty).
    void start();

    /// Sammutus on päätetty: ikkunan sulkeminen (QApplication::quit) ei enää kysy varmistusta.
    void allowClose() { quitting_ = true; emit closingDown(); }

    /// Lisää täysruudun näkymän kuoren päälle (aloitusruutu pysyy sen päällä, kunnes se häipyy).
    void addScreen(ScreenWidget* screen);
    /// Sammuttaa heti ilman varmistusta (moduulin pyyntö `request_shutdown` ilman `confirm`-arvoa).
    void shutdownNow();
    void clientGone(ClientConnection* client);

    // --- Tehtäväpalkin ikkunavalikko (protokolla 14): oikea painike ikkunapainikkeessa ---
    /// Moduuli tilaa (tai peruu) `task_menu_request`-tapahtumat: tilaajista uusin saa pyynnön ja päättää valikon sisällön. Ilman tilaajaa isäntä näyttää oman vähimmäisvalikon.
    void subscribeTaskMenu(ClientConnection* client, bool on);
    /// Näyttää moduulin määrittelemän valikon (`popup_menu`); paikka (globaali) puuttuessaan viimeisen pyynnön paikka. Valinta palaa `menu_action`-tapahtumana.
    bool popupTaskMenu(ClientConnection* client, int taskId, const QList<MenuEntry>& items, const QPoint* pos, QString* code, QString* error);
    /// Suorittaa ikkunakäskyn (`task_command`): activate, close, kill, minimize, restore, maximize, snap_left, snap_right, to_workspace, sticky, above, move_by, resize_by.
    /// `args` on viestin muut kentät (workspace, on, dx, dy, dw, dh).
    bool runTaskCommand(int taskId, const QString& command, const QJsonObject& args, QString* code, QString* error);
    /// "Aina päällimmäisenä": tuo ikkunan tavallisten päälle ja pitää sen siellä. Ohjelman ikkunalle päivittää myös _NET_WM_STATE:n.
    void setWindowAbove(FrameWindow* sub, bool on);
    bool debugTaskMenu(int row) { return taskBar_->debugTaskMenu(row); }

    // --- testaus ---
    /// Sammutusvahvistuksen tila ja ohjaus: action = "" (vain tila), "yes", "no", "escape" tai "enter".
    QJsonObject debugShutdown(const QString& action);
    QJsonObject debugUi() const;
    /// Testaus: "taskbar" tai "startmenu" -QML-näkymä (null, jos ei ole).
    QmlView* debugQml(const QString& which) const;
    QmlView* debugFrame(const QString& which) const;
    /// Ilmoitusalue: aloittaa StatusNotifier-isännän (istuntobussi); ei tee mitään, jos väylää ei ole.
    void startTray();
    QJsonObject debugTray() const;
    void debugTrayClick(int id, const QString& button, int delta);
    void setStartMenu(ClientConnection* client, const QList<MenuEntry>& entries);
    QJsonArray debugStartMenu() const;
    bool debugTriggerStart(const QString& id);

signals:
    /// Tehtäväpalkin QML lähetti tapahtuman, jota isäntä ei itse käsittele: välitetään sen QML:n asettaneelle moduulille (`shell_qml_event`).
    void shellQmlEvent(const QString& target, const QString& name, const QJsonValue& value);
    void monitorsChanged();
    void shutdownConfirmed();
    void workspaceRequested(int index);
    /// Sammutus alkaa: ikkunanhallinta vapauttaa ohjelmien ikkunat ennen kehysten sulkemista.
    void closingDown();

public slots:
    void requestShutdown();

protected:
    void closeEvent(QCloseEvent* event) override;
    bool eventFilter(QObject* watched, QEvent* event) override;
    void showEvent(QShowEvent* event) override;
    void moveEvent(QMoveEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

private:
    void applyFont();
    void applyAppStyle();
    void relayoutMonitors();
    void layoutScreens();
    /// Tehtäväpalkin ikkuna oikeaan paikkaan (varatun tilan tai päänäytön alareunan kohdalle) ja kehysten päälle.
    void syncTaskbar();
    void raiseTaskbar();
    QRect primaryLocalRect() const;
    QWidget* curtain_ = nullptr;   // musta peite muiden näyttöjen päällä, kun aloitus- tai täysruudun näkymä on esillä (sisältö keskitetään päänäytölle)
    bool multi_ = false;
    bool spanMonitors_ = false;

    Desktop* desktop_;
    FrameRegistry* frames_;
    QWidget* taskWin_ = nullptr;      // tehtäväpalkin oma ylätason ikkuna: pysyy ikkunakehysten päällä
    QWidget* taskSpacer_ = nullptr;   // varaa tehtäväpalkin paikan kuoren asettelussa (yksi näyttö)
    TaskBar* taskBar_;
    Splash* splash_ = nullptr;
    ObjectDesktop* objects_ = nullptr;
    WindowManager* wm_ = nullptr;
    QIcon icon_;
    QPixmap mark_;
    QFont baseFont_;
    bool quitting_ = false;
    QMargins margins_;
    bool fullscreenMode_ = false;
    TrayHost* tray_ = nullptr;
    bool trayEnabled_ = false;
    QString specDir_;
    QPointer<QWidget> shutdownDialog_;   // avoin sammutusvahvistus (QML)
    QPointer<FrameWindow> focusBeforeScreen_;   // täysruudun näkymän avautuessa aktiivinen ikkuna: saa kohdistuksen takaisin, kun näkymä sulkeutuu
    QList<QPointer<QObject>> taskMenuSubs_;   // task_menu_request -tilaajat (ClientConnection), uusin viimeisenä
    QPoint lastTaskMenuPos_;
    FrameWindow* taskById(int id) const;
    void onTaskMenuRequested(FrameWindow* sub, const QPoint& globalPos);
    void showDefaultTaskMenu(FrameWindow* sub, const QPoint& globalPos);
};
