# PKDesktop

Start: `pkdesktop` (full screen) or `pkdesktop --windowed` (in a window). The first start creates the first user.
Quit: Start → Shut down.

Requirements: Java 21 or newer and the Qt 6 run-time libraries (Widgets, Network, Sql and the SQLite driver).
Debian/Ubuntu: `sudo apt install default-jre-headless libqt6widgets6 libqt6network6 libqt6sql6 libqt6sql6-sqlite`
(the `.deb` package installs them automatically).

As a desktop environment of its own: choose "PKDesktop" as the session in the login screen (`pkdesktop-session`, no
window manager).

Types, fields and rules: `share/pkdesktop/spec/types.xml` (guide: `share/pkdesktop/spec/SPEC.md`).
The users' desktops are saved in the folder `~/.pkdesktop/users/<user>/`.
The user interface is in Finnish.
