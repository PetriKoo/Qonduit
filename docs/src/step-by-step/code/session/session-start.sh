# ~/.config/pkdesktop/session-start.sh
# Sourced (not executed) by my-pkdesktop-session once per login, after the X server is up and before the desktop starts.
# Everything here runs with the session's environment; keep it fast and never wait for a program to end - start long-running ones with &.

# --- Keyboard ------------------------------------------------------------------------------
# Layouts and a key to switch (here Alt+Shift), repeat after 300 ms, 40 characters per second.
setxkbmap -layout us,fi -option grp:alt_shift_toggle
xset r rate 300 40

# --- Screen blanking and display power saving ----------------------------------------------
# After 10 minutes of inactivity the X screensaver is activated (this is the event a screen locker listens for);
# the monitor goes to standby after 15 minutes, suspend after 20, off after 30.
xset s 600 600
xset dpms 900 1200 1800

# --- Locking when idle or when the laptop suspends ------------------------------------------
# xss-lock reacts to the X screensaver event above and to `loginctl lock-session`, and delays suspend until the screen is locked.
command -v xss-lock >/dev/null 2>&1 && command -v i3lock >/dev/null 2>&1 && xss-lock --transfer-sleep-lock -- i3lock -n -c 202030 &

# --- Monitors ----------------------------------------------------------------------------------
# Run the script that arandr saved (Layout -> Save As), if you made one.
[ -x "$HOME/.screenlayout/layout.sh" ] && "$HOME/.screenlayout/layout.sh"

# --- Touchpad (libinput): tap to click, natural scrolling ---------------------------------------
# List devices with `xinput list`; replace the name with yours.
# xinput set-prop "SynPS/2 Synaptics TouchPad" "libinput Tapping Enabled" 1
# xinput set-prop "SynPS/2 Synaptics TouchPad" "libinput Natural Scrolling Enabled" 1

# --- Cursor theme and size for X programs that read X resources ----------------------------------
export XCURSOR_THEME="${XCURSOR_THEME:-Adwaita}"
export XCURSOR_SIZE="${XCURSOR_SIZE:-24}"
