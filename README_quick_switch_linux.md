# Quick Switch für Linux

Dieses Skript ist eine Linux-/Wayland-orientierte Nachbildung der Idee von `public-quick-switch`:
- kleines Overlay
- Suchfeld oben
- offene Fenster live filtern
- Enter fokussiert das ausgewählte Fenster
- gedacht zum Start über einen eigenen Shortcut im Compositor/Desktop

## Unterstützte Backends

- Hyprland
- Niri
- Sway
- X11 mit `wmctrl`

## Start

```bash
python3 quick_switch_linux.py
```

## Abhängigkeiten

### Arch / EndeavourOS

```bash
sudo pacman -S python tk jq wmctrl
```

Dazu je nach Setup mindestens eines davon:
- `hyprland`
- `niri`
- `sway`

## Empfehlenswerte Shortcut-Bindings

### Hyprland

```ini
bind = ALT, TAB, exec, python3 /voller/pfad/quick_switch_linux.py
```

### Niri

```kdl
Mod+Tab { spawn "python3" "/voller/pfad/quick_switch_linux.py"; }
```

### Sway

```ini
bindsym Mod1+Tab exec python3 /voller/pfad/quick_switch_linux.py
```

## Bedienung

- Tippen = filtern
- Pfeil hoch/runter = Auswahl ändern
- Enter = Fenster fokussieren
- Esc = schließen
- Ctrl+R = Fensterliste neu laden

## Grenzen

- Kein globaler Hotkey direkt im Skript. Unter Linux ist das auf Wayland absichtlich compositor-spezifisch, daher legst du den Shortcut im Desktop/Compositor an.
- KDE Plasma und GNOME haben eigene Window-Management-Wege; dieses Skript zielt auf Hyprland/Niri/Sway bzw. X11.
