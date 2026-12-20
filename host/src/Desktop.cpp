#include "ShellInternal.h"

// The wallpaper by the theme: a gradient with glows or an image (fill, fit, center or tile)
QPixmap makeWallpaper(const QSize& size) {
    const Theme::Wallpaper& wp = Theme::instance().wallpaper();
    QPixmap pm(size);
    QPainter p(&pm);
    p.setRenderHint(QPainter::Antialiasing);
    p.setRenderHint(QPainter::SmoothPixmapTransform);
    QLinearGradient base(0, 0, size.width(), size.height());
    base.setColorAt(0, wp.from);
    base.setColorAt(1, wp.to);
    p.fillRect(pm.rect(), base);

    const QImage img = wp.type == "image" ? Theme::instance().wallpaperImage() : QImage();
    if (!img.isNull()) {
        if (wp.mode == "tile") {
            p.drawTiledPixmap(pm.rect(), QPixmap::fromImage(img));
        } else if (wp.mode == "center") {
            p.drawImage((size.width() - img.width()) / 2, (size.height() - img.height()) / 2, img);
        } else {
            const auto policy = wp.mode == "fit" ? Qt::KeepAspectRatio : Qt::KeepAspectRatioByExpanding;
            const QImage scaled = img.scaled(size, policy, Qt::SmoothTransformation);
            p.drawImage((size.width() - scaled.width()) / 2, (size.height() - scaled.height()) / 2, scaled);
        }
        return pm;   // no glows are drawn on top of an image
    }

    const qreal big = qMax(size.width(), size.height());
    for (const Theme::Glow& g : wp.glows) {
        QColor c = g.color;
        QRadialGradient grad(size.width() * g.x, size.height() * g.y, big * g.radius);
        grad.setColorAt(0, c);
        c.setAlpha(0);
        grad.setColorAt(1, c);
        p.fillRect(pm.rect(), grad);
    }
    return pm;
}

// --- Desktop -----------------------------------------------------------------------------------

Desktop::Desktop(QWidget* parent) : QMdiArea(parent) {
    setActivationOrder(QMdiArea::ActivationHistoryOrder);
    setFrameShape(QFrame::NoFrame);
    connect(&Theme::instance(), &Theme::changed, this, [this] {
        caches_.clear();   // the wallpaper is redrawn when the theme changes
        viewport()->update();
        pushWallpaper();
    });
    connect(&ShellQml::instance(), &ShellQml::changed, this, [this](const QString& target) { if (target == "wallpaper") applyWallpaperQml(); });
}

// The wallpaper's data for the QML from the theme: type, mode, from, to, glows (x, y, radius relative to the screen; color) and for the image type image (data URL)
void Desktop::pushWallpaper() {
    if (walls_.isEmpty()) return;
    const Theme::Wallpaper& wp = Theme::instance().wallpaper();
    QVariantList glows;
    for (const Theme::Glow& g : wp.glows) glows.append(QVariantMap{{"x", g.x}, {"y", g.y}, {"radius", g.radius}, {"color", g.color.name(QColor::HexArgb)}});
    QVariantMap w{{"type", wp.type}, {"mode", wp.mode}, {"from", wp.from.name(QColor::HexArgb)}, {"to", wp.to.name(QColor::HexArgb)}, {"glows", glows}, {"image", QString()}};
    if (wp.type == "image") {
        static qint64 lastKey = 0;
        static QString lastUrl;
        const QImage img = Theme::instance().wallpaperImage();
        if (!img.isNull()) {
            if (img.cacheKey() != lastKey || lastUrl.isEmpty()) {
                QByteArray png;
                QBuffer buf(&png);
                buf.open(QIODevice::WriteOnly);
                img.save(&buf, "PNG");
                lastUrl = "data:image/png;base64," + QString::fromLatin1(png.toBase64());
                lastKey = img.cacheKey();
            }
            w.insert("image", lastUrl);
        }
    }
    QVariantMap data = ShellQml::instance().data("wallpaper");
    data.insert("wallpaper", w);
    for (QmlView* v : std::as_const(walls_)) if (v) v->mergeData(data);
}

void Desktop::dropWalls() {
    for (QmlView* v : std::as_const(walls_)) delete v;
    walls_.clear();
    wallSource_.clear();
}

void Desktop::applyWallpaperQml() {
    const QString src = ShellQml::instance().source("wallpaper");
    if (src.isEmpty()) {
        if (!walls_.isEmpty()) { dropWalls(); viewport()->update(); }
        return;
    }
    const int count = qMax(1, int(areas_.size()));
    while (walls_.size() < count) {   // one view per display
        auto* v = new QmlView(nullptr, "wallpaper", {});
        ShellQml::instance().watch(v, "wallpaper");
        v->setParent(viewport());
        v->setMinimumSize(0, 0);
        v->setAttribute(Qt::WA_TransparentForMouseEvents);
        walls_.append(v);
        wallSource_.clear();   // a new view needs the source
    }
    while (walls_.size() > count) delete walls_.takeLast();
    layoutAreas();
    if (wallSource_ != src) {
        pushWallpaper();   // the state ready before loading
        for (QmlView* v : std::as_const(walls_)) {
            QString err;
            if (!v->load(src, &err)) {
                ShellQml::instance().reportError("wallpaper", err);
                dropWalls();
                viewport()->update();
                return;
            }
        }
        wallSource_ = src;
    }
    pushWallpaper();
    for (QmlView* v : std::as_const(walls_)) { v->lower(); v->show(); }
}

void Desktop::setBackdrop(QWidget* widget) {
    backdrop_ = widget;
    widget->setParent(viewport());
    widget->setGeometry(viewport()->rect());
    widget->show();
    layoutAreas();
}

void Desktop::setAreas(const QList<DesktopArea>& areas) {
    areas_ = areas;
    caches_.clear();
    if (!walls_.isEmpty()) applyWallpaperQml();   // the number of views follows the number of displays
    layoutAreas();
    viewport()->update();
}

void Desktop::setMonitorPane(const QString& monitorName, QWidget* pane) {
    if (QWidget* old = monitorPanes_.value(monitorName)) if (old != pane) old->hide();
    if (pane) {
        monitorPanes_[monitorName] = pane;
        pane->setParent(viewport());
        pane->show();
    } else {
        monitorPanes_.remove(monitorName);
    }
    layoutAreas();
}

// The wallpapers and icon panes in their places: one display = the whole viewport; more = one for each display
void Desktop::layoutAreas() {
    const QRect all = viewport()->rect();
    if (areas_.isEmpty()) {
        if (!walls_.isEmpty() && walls_.first()) walls_.first()->setGeometry(all);
        if (backdrop_) backdrop_->setGeometry(all);
        for (auto it = monitorPanes_.begin(); it != monitorPanes_.end(); ++it) if (it.value()) it.value()->hide();
    } else {
        for (int i = 0; i < areas_.size() && i < walls_.size(); ++i) if (walls_[i]) walls_[i]->setGeometry(areas_[i].rect);
        QSet<QString> shown;
        for (const DesktopArea& a : std::as_const(areas_)) {
            if (a.primary) {
                if (backdrop_) backdrop_->setGeometry(a.work);
            } else if (QWidget* pane = monitorPanes_.value(a.name)) {
                pane->setGeometry(a.work);
                pane->show();
                shown.insert(a.name);
            }
        }
        for (auto it = monitorPanes_.begin(); it != monitorPanes_.end(); ++it) if (it.value() && !shown.contains(it.key())) it.value()->hide();
    }
    for (QmlView* v : std::as_const(walls_)) if (v) v->lower();
    for (auto it = monitorPanes_.begin(); it != monitorPanes_.end(); ++it) if (it.value()) it.value()->lower();
    if (backdrop_) backdrop_->lower();
    for (QmlView* v : std::as_const(walls_)) if (v) v->lower();   // the wallpaper to the bottom
}

void Desktop::resizeEvent(QResizeEvent* event) {
    QMdiArea::resizeEvent(event);
    layoutAreas();
    emit areaResized();
}

void Desktop::paintEvent(QPaintEvent*) {
    if (!walls_.isEmpty()) return;   // the QML draws the background
    QPainter p(viewport());
    const QList<QRect> rects = [&] {
        QList<QRect> r;
        if (areas_.isEmpty()) r << viewport()->rect();
        else for (const DesktopArea& a : areas_) r << a.rect;
        return r;
    }();
    for (const QRect& r : rects) {
        QPixmap& pm = caches_[r.size()];   // drawn only when the size changes
        if (pm.isNull()) pm = makeWallpaper(r.size());
        p.drawPixmap(r.topLeft(), pm);
    }
}
