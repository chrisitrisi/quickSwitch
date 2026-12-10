# quickSwitch

**A tiny, keyboard-driven window switcher and app launcher for Linux.** Press your hotkey, type a few letters, hit Enter. Works on Hyprland, Niri, Sway, KDE Plasma (Wayland) and X11.

One Python file, no config, no daemon.

![quickSwitch showing open windows and installed apps](docs/screenshot.png)

## Features

- **Fuzzy search** across all open windows: app name, window title and workspace
- **Launch apps too:** installed `.desktop` applications show up below your windows (marked with `+`), so one hotkey both switches and starts programs
- **Focused window marked** with `★`, workspace shown in `[brackets]`
- **Auto-detects your desktop:** Hyprland, Niri, Sway, KDE Plasma on Wayland (via `kdotool`), or any X11 window manager (via `wmctrl`)
- **Single instance:** pressing the hotkey again while it is open does nothing, so you never stack up windows
- **Fully keyboard driven**, but the mouse works too (click, double-click, drag the window)

![Typing "fi" filters to Firefox and Spotify](docs/screenshot-filter.png)

## Installation

```bash
git clone https://github.com/chrisitrisi/quickSwitch.git
cd quickSwitch
chmod +x quick_switch_linux.py
```

Dependencies are Python 3 with Tk, plus the tool for your desktop:

| Desktop | Extra tool |
|---|---|
| Hyprland | `hyprctl` (ships with Hyprland) |
| Niri | `niri` (ships with Niri) |
| Sway | `swaymsg` (ships with Sway) |
| KDE Plasma (Wayland) | [`kdotool`](https://github.com/jinliu/kdotool) |
| X11 (any WM) | `wmctrl` |

**Arch / EndeavourOS**

```bash
sudo pacman -S python tk wmctrl
```

**Debian / Ubuntu**

```bash
sudo apt install python3 python3-tk wmctrl
```

**Fedora**

```bash
sudo dnf install python3 python3-tkinter wmctrl
```

Optional: `gtk-launch` (part of GTK) is used to start apps when available.

## Bind it to a hotkey

quickSwitch does not grab a global hotkey itself. On Wayland that is the compositor's job, so add a binding there. Replace the path with where you cloned it.

**Hyprland** (`hyprland.conf`)

```ini
bind = ALT, TAB, exec, python3 /path/to/quick_switch_linux.py
```

**Niri** (`config.kdl`, inside `binds { }`)

```kdl
Mod+Tab { spawn "python3" "/path/to/quick_switch_linux.py"; }
```

**Sway** (`config`)

```ini
bindsym Mod1+Tab exec python3 /path/to/quick_switch_linux.py
```

**KDE Plasma / X11 desktops:** add a custom shortcut in your system settings that runs `python3 /path/to/quick_switch_linux.py`.

## Usage

| Key | Action |
|---|---|
| type | filter windows and apps |
| `↑` / `↓` | move selection |
| `Page Up` / `Page Down` | jump 10 entries |
| `Enter` | focus the window or launch the app |
| `Esc` | close |
| `Ctrl` + `R` | reload the window list |

## Limitations

- GNOME on Wayland is not supported, because GNOME does not expose a way to list and focus windows from outside.
- On KDE Plasma Wayland without `kdotool`, only XWayland windows are visible.
- Some status messages in the UI are in German.

## Contributing

Issues and pull requests are welcome, especially new backends (GNOME, river, labwc, …) and bug reports from setups I have not tested.

A German version of this README is in [README.de.md](README.de.md).
