#!/usr/bin/env python3
import configparser
import fcntl
import json
import os
import shlex
import shutil
import subprocess
import sys
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class WindowItem:
    backend: str
    wid: str
    title: str
    app: str
    workspace: str = ""
    focused: bool = False
    kind: str = "window"
    desktop_id: str = ""
    exec_cmd: str = ""

    @property
    def label(self) -> str:
        if self.kind == "app":
            left = self.app or "App"
            right = self.title or "Unnamed application"
            return f"+ {left} — {right}"

        left = self.app or "Unknown"
        right = self.title or "Untitled"
        ws = f" [{self.workspace}]" if self.workspace else ""
        star = "★ " if self.focused else ""
        return f"{star}{left} — {right}{ws}"


class BackendError(RuntimeError):
    pass


def run_quiet(cmd: list[str]) -> bool:
    try:
        subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return True
    except Exception:
        return False


def capslock_led_is_on() -> bool:
    led_paths = list(Path("/sys/class/leds").glob("*::capslock/brightness"))

    for path in led_paths:
        try:
            if path.read_text().strip() == "1":
                return True
        except Exception:
            pass

    return False


def turn_capslock_off() -> None:
    if not capslock_led_is_on():
        return

    if shutil.which("ydotool"):
        run_quiet(["ydotool", "key", "58:1", "58:0"])
        return

    if shutil.which("xdotool"):
        run_quiet(["xdotool", "key", "Caps_Lock"])
        return

    if shutil.which("wtype"):
        run_quiet(["wtype", "-P", "Caps_Lock", "-p", "Caps_Lock"])
        return


class Backend:
    name = "unknown"

    def list_windows(self) -> List[WindowItem]:
        raise NotImplementedError

    def focus(self, item: WindowItem) -> None:
        raise NotImplementedError


class HyprlandBackend(Backend):
    name = "hyprland"

    def list_windows(self) -> List[WindowItem]:
        out = subprocess.check_output(["hyprctl", "-j", "clients"], text=True)
        raw = json.loads(out)
        items: List[WindowItem] = []

        for c in raw:
            items.append(
                WindowItem(
                    backend=self.name,
                    wid=str(c.get("address", "")),
                    title=str(c.get("title") or ""),
                    app=str(c.get("class") or c.get("initialClass") or ""),
                    workspace=str(
                        (c.get("workspace") or {}).get("name")
                        or (c.get("workspace") or {}).get("id")
                        or ""
                    ),
                    focused=bool(c.get("focusHistoryID", 999999) == 0)
                    or bool(c.get("focused", False)),
                )
            )

        return [i for i in items if i.wid]

    def focus(self, item: WindowItem) -> None:
        subprocess.check_call(
            ["hyprctl", "dispatch", "focuswindow", f"address:{item.wid}"]
        )


class SwayBackend(Backend):
    name = "sway"

    def list_windows(self) -> List[WindowItem]:
        out = subprocess.check_output(["swaymsg", "-t", "get_tree", "-r"], text=True)
        tree = json.loads(out)
        items: List[WindowItem] = []

        def walk(node: dict, workspace: str = "") -> None:
            nonlocal items

            ntype = node.get("type")

            if ntype == "workspace":
                workspace = str(node.get("name") or node.get("id") or "")

            wp = node.get("window_properties") or {}
            app = str(node.get("app_id") or wp.get("class") or wp.get("instance") or "")
            title = str(node.get("name") or "")

            if ntype == "con" and node.get("id") is not None and (app or title):
                items.append(
                    WindowItem(
                        backend=self.name,
                        wid=str(node.get("id")),
                        title=title,
                        app=app,
                        workspace=workspace,
                        focused=bool(node.get("focused", False)),
                    )
                )

            for child in node.get("nodes", []):
                walk(child, workspace)

            for child in node.get("floating_nodes", []):
                walk(child, workspace)

        walk(tree)
        return items

    def focus(self, item: WindowItem) -> None:
        subprocess.check_call(["swaymsg", f"[con_id={item.wid}]", "focus"])


class NiriBackend(Backend):
    name = "niri"

    def list_windows(self) -> List[WindowItem]:
        out = subprocess.check_output(["niri", "msg", "--json", "windows"], text=True)
        raw = json.loads(out)
        items: List[WindowItem] = []

        for w in raw:
            items.append(
                WindowItem(
                    backend=self.name,
                    wid=str(w.get("id", "")),
                    title=str(w.get("title") or ""),
                    app=str(w.get("app_id") or ""),
                    workspace=str(w.get("workspace_id") or ""),
                    focused=bool(w.get("is_focused", False))
                    or bool(w.get("is_active", False)),
                )
            )

        return [i for i in items if i.wid]

    def focus(self, item: WindowItem) -> None:
        subprocess.check_call(
            ["niri", "msg", "action", "focus-window", "--id", item.wid]
        )


class KDotoolBackend(Backend):
    name = "kde-wayland"

    def list_windows(self) -> List[WindowItem]:
        try:
            out = subprocess.check_output(
                ["kdotool", "search", "--all", ".*"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except subprocess.CalledProcessError:
            return []

        items: List[WindowItem] = []
        seen = set()

        for wid in [line.strip() for line in out.splitlines() if line.strip()]:
            if wid in seen:
                continue

            seen.add(wid)

            try:
                title = subprocess.check_output(
                    ["kdotool", "getwindowname", wid],
                    text=True,
                    stderr=subprocess.DEVNULL,
                ).strip()
            except subprocess.CalledProcessError:
                title = ""

            try:
                app = subprocess.check_output(
                    ["kdotool", "getwindowclassname", wid],
                    text=True,
                    stderr=subprocess.DEVNULL,
                ).strip()
            except subprocess.CalledProcessError:
                app = ""

            if not (title or app):
                continue

            items.append(WindowItem(self.name, wid, title, app))

        return items

    def focus(self, item: WindowItem) -> None:
        subprocess.check_call(["kdotool", "windowactivate", item.wid])


class X11Backend(Backend):
    name = "x11"

    def list_windows(self) -> List[WindowItem]:
        out = subprocess.check_output(["wmctrl", "-lx"], text=True)
        items: List[WindowItem] = []

        for line in out.splitlines():
            parts = line.split(None, 4)

            if len(parts) < 5:
                continue

            wid, _desktop, _host, wm_class, title = parts
            app = wm_class.split(".")[-1] if "." in wm_class else wm_class
            items.append(WindowItem(self.name, wid, title, app))

        return items

    def focus(self, item: WindowItem) -> None:
        subprocess.check_call(["wmctrl", "-ia", item.wid])


class NullBackend(Backend):
    name = "unsupported-wayland"

    def list_windows(self) -> List[WindowItem]:
        return []

    def focus(self, item: WindowItem) -> None:
        raise BackendError("Kein Fenster-Backend für diesen Wayland-Desktop verfügbar.")


def _desktop_entry_paths() -> List[Path]:
    paths = [Path.home() / ".local/share/applications"]
    xdg_data_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")

    for base in xdg_data_dirs.split(":"):
        if base:
            paths.append(Path(base) / "applications")

    return [p for p in paths if p.exists()]


def load_desktop_apps() -> List[WindowItem]:
    apps = {}

    for base in _desktop_entry_paths():
        for path in base.glob("*.desktop"):
            try:
                cp = configparser.ConfigParser(interpolation=None)
                cp.read(path, encoding="utf-8")

                if "Desktop Entry" not in cp:
                    continue

                sec = cp["Desktop Entry"]

                if sec.get("Type", "Application") != "Application":
                    continue

                if sec.get("NoDisplay", "false").lower() == "true":
                    continue

                name = sec.get("Name", "").strip()
                exec_cmd = sec.get("Exec", "").strip()
                desktop_id = path.name

                if not name or not exec_cmd:
                    continue

                app_name = sec.get("StartupWMClass", "").strip() or name

                apps[desktop_id] = WindowItem(
                    backend="desktop",
                    wid=desktop_id,
                    title=name,
                    app=app_name,
                    kind="app",
                    desktop_id=desktop_id,
                    exec_cmd=exec_cmd,
                )

            except Exception:
                continue

    return sorted(apps.values(), key=lambda x: (x.app.lower(), x.title.lower()))


def launch_desktop_item(item: WindowItem) -> None:
    if item.desktop_id and shutil.which("gtk-launch"):
        subprocess.Popen(["gtk-launch", item.desktop_id])
        return

    cmd = item.exec_cmd
    cleaned = []

    for token in shlex.split(cmd):
        if token.startswith("%"):
            continue

        cleaned.append(token)

    if not cleaned:
        raise BackendError("Desktop-App hat keinen startbaren Befehl.")

    subprocess.Popen(cleaned)


class QuickSwitchApp:
    def __init__(self, backend: Backend):
        self.backend = backend
        self.session_type = os.environ.get("XDG_SESSION_TYPE", "")
        self.desktop_apps = load_desktop_apps()

        self.root = tk.Tk()
        self.root.title("Quick Switch")
        self.root.overrideredirect(False)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#111111")

        self.root.bind("<Escape>", lambda e: self.close_app())
        self.root.bind("<Control-r>", lambda e: self.refresh())
        self.root.bind("<Button-1>", self.keep_entry_focus, add="+")

        width = 980
        height = 520
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max((sw - width) // 2, 0)
        y = max((sh - height) // 5, 0)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

        outer = tk.Frame(
            self.root,
            bg="#111111",
            highlightbackground="#333333",
            highlightthickness=1,
        )
        outer.pack(fill="both", expand=True, padx=10, pady=10)

        self.header = tk.Label(
            outer,
            text=f"Quick Switch — backend: {backend.name}    Enter=open    Esc=close    Ctrl+R=refresh",
            bg="#111111",
            fg="#d0d0d0",
            anchor="w",
            padx=12,
            pady=10,
            font=("Sans", 11),
        )
        self.header.pack(fill="x")

        self.query = tk.StringVar()

        self.entry = tk.Entry(
            outer,
            textvariable=self.query,
            bg="#181818",
            fg="#ffffff",
            insertbackground="#ffffff",
            relief="flat",
            font=("Sans", 18),
        )
        self.entry.pack(fill="x", padx=12, pady=(0, 10), ipady=10)

        self.entry.bind("<KeyRelease>", self.on_query_change)
        self.entry.bind("<FocusOut>", lambda e: self.root.after(10, self.ensure_entry_focus))
        self.entry.bind("<Down>", self.move_down)
        self.entry.bind("<Up>", self.move_up)
        self.entry.bind("<Return>", self.activate_selected)
        self.entry.bind("<Prior>", self.page_up)
        self.entry.bind("<Next>", self.page_down)

        self.status = tk.Label(
            outer,
            text="",
            bg="#111111",
            fg="#8f8f8f",
            anchor="w",
            padx=12,
            pady=2,
            font=("Sans", 10),
        )
        self.status.pack(fill="x")

        frame = tk.Frame(outer, bg="#111111")
        frame.pack(fill="both", expand=True, padx=12, pady=(4, 12))

        self.listbox = tk.Listbox(
            frame,
            bg="#181818",
            fg="#f2f2f2",
            selectbackground="#2b5fff",
            selectforeground="#ffffff",
            activestyle="none",
            relief="flat",
            borderwidth=0,
            font=("Sans", 14),
        )
        self.listbox.pack(side="left", fill="both", expand=True)

        self.listbox.bind("<Double-Button-1>", self.activate_selected)
        self.listbox.bind("<ButtonRelease-1>", self.on_listbox_click)
        self.listbox.bind("<Return>", self.activate_selected)
        self.listbox.bind("<Escape>", lambda e: self.close_app())

        scrollbar = tk.Scrollbar(frame, command=self.listbox.yview)
        scrollbar.pack(side="right", fill="y")
        self.listbox.config(yscrollcommand=scrollbar.set)

        self.all_windows: List[WindowItem] = []
        self.filtered: List[WindowItem] = []

        self.refresh()

        self.root.after(1, self.ensure_entry_focus)
        self.root.after(50, self.ensure_entry_focus)
        self.root.after(150, self.ensure_entry_focus)
        self.root.after(350, self.keep_focus_alive)

        self.drag_start_x = 0
        self.drag_start_y = 0

        for widget in (self.header, self.status, outer):
            widget.bind("<ButtonPress-1>", self.start_drag, add="+")
            widget.bind("<B1-Motion>", self.do_drag, add="+")

        self.root.protocol("WM_DELETE_WINDOW", self.close_app)

        self.root.after(700, turn_capslock_off)

    def close_app(self):
        turn_capslock_off()
        self.root.destroy()

    def ensure_entry_focus(self):
        try:
            self.root.lift()
            self.root.focus_force()
            self.entry.focus_force()
            self.entry.icursor(tk.END)
            self.entry.focus_set()
        except Exception:
            pass

    def keep_focus_alive(self):
        try:
            current = self.root.focus_get()

            if current not in (self.entry,):
                self.ensure_entry_focus()

        except Exception:
            pass

        self.root.after(350, self.keep_focus_alive)

    def keep_entry_focus(self, _event=None):
        self.root.after(1, self.ensure_entry_focus)

    def on_listbox_click(self, _event=None):
        try:
            sel = self.listbox.curselection()

            if sel:
                self.listbox.activate(sel[0])

        finally:
            self.root.after(1, self.ensure_entry_focus)

    def start_drag(self, event):
        self.drag_start_x = event.x_root
        self.drag_start_y = event.y_root

    def do_drag(self, event):
        try:
            dx = event.x_root - self.drag_start_x
            dy = event.y_root - self.drag_start_y
            x = self.root.winfo_x() + dx
            y = self.root.winfo_y() + dy
            self.root.geometry(f"+{x}+{y}")
            self.drag_start_x = event.x_root
            self.drag_start_y = event.y_root

        except Exception:
            pass

    def fuzzy_score(self, query: str, text: str) -> Optional[int]:
        if not query:
            return 0

        q = query.lower()
        t = text.lower()
        pos = -1
        score = 0

        for ch in q:
            nxt = t.find(ch, pos + 1)

            if nxt == -1:
                return None

            gap = nxt - pos - 1
            score += gap
            pos = nxt

        if t.startswith(q):
            score -= 20

        if q in t:
            score -= 10

        return score

    def refresh(self) -> None:
        try:
            self.all_windows = self.backend.list_windows()

        except Exception as exc:
            self.status.config(text=f"Fehler beim Lesen der Fenster: {exc}")
            self.all_windows = []

        self.apply_filter()

    def combined_items(self) -> List[WindowItem]:
        return list(self.all_windows) + list(self.desktop_apps)

    def apply_filter(self) -> None:
        q = self.query.get().strip()
        ranked = []

        for item in self.combined_items():
            hay = f"{item.app} {item.title} {item.workspace}".strip()
            score = self.fuzzy_score(q, hay)

            if score is not None:
                kind_bias = 0 if item.kind == "window" else 500
                ranked.append(
                    (
                        score + kind_bias,
                        kind_bias,
                        item.app.lower(),
                        item.title.lower(),
                        item,
                    )
                )

        ranked.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        self.filtered = [r[-1] for r in ranked]

        self.listbox.delete(0, tk.END)

        for item in self.filtered:
            self.listbox.insert(tk.END, item.label)

        if self.filtered:
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(0)
            self.listbox.activate(0)
            self.listbox.see(0)

        total_windows = len(self.all_windows)
        visible_windows = sum(1 for i in self.filtered if i.kind == "window")
        visible_apps = sum(1 for i in self.filtered if i.kind == "app")

        extra = ""

        if self.session_type == "wayland" and self.backend.name == "x11":
            extra = "  |  Wayland erkannt: sichtbar sind hier nur XWayland-Fenster; für native Plasma-Fenster installiere kdotool."

        elif self.backend.name == "kde-wayland":
            extra = "  |  KDE/Wayland erkannt: native Plasma-Fenster werden über KWin abgefragt."

        self.status.config(
            text=f"{visible_windows}/{total_windows} Fenster, {visible_apps} Apps{extra}"
        )

    def on_query_change(self, _event=None):
        self.apply_filter()

    def _move_to(self, idx: int):
        if not self.filtered:
            return "break"

        idx = max(0, min(idx, len(self.filtered) - 1))

        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        self.listbox.activate(idx)
        self.listbox.see(idx)

        return "break"

    def move_down(self, _event=None):
        sel = self.listbox.curselection()
        idx = sel[0] if sel else -1
        return self._move_to(idx + 1)

    def move_up(self, _event=None):
        sel = self.listbox.curselection()
        idx = sel[0] if sel else 0
        return self._move_to(idx - 1)

    def page_down(self, _event=None):
        sel = self.listbox.curselection()
        idx = sel[0] if sel else 0
        return self._move_to(idx + 10)

    def page_up(self, _event=None):
        sel = self.listbox.curselection()
        idx = sel[0] if sel else 0
        return self._move_to(idx - 10)

    def activate_selected(self, _event=None):
        sel = self.listbox.curselection()

        if not sel:
            return "break"

        item = self.filtered[sel[0]]

        try:
            if item.kind == "app":
                launch_desktop_item(item)
            else:
                self.backend.focus(item)

            self.close_app()

        except Exception as exc:
            self.status.config(text=f"Öffnen fehlgeschlagen: {exc}")

        return "break"

    def run(self) -> None:
        self.root.mainloop()


def detect_backend() -> Backend:
    session_type = os.environ.get("XDG_SESSION_TYPE", "")

    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        return HyprlandBackend()

    if os.environ.get("NIRI_SOCKET") and shutil.which("niri"):
        return NiriBackend()

    if os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
        return SwayBackend()

    current_desktop = (
        os.environ.get("XDG_CURRENT_DESKTOP", "")
        + ":"
        + os.environ.get("DESKTOP_SESSION", "")
    ).lower()

    if "kde" in current_desktop or "plasma" in current_desktop:
        if session_type == "wayland" and shutil.which("kdotool"):
            return KDotoolBackend()

    if session_type == "x11" and shutil.which("wmctrl"):
        return X11Backend()

    if session_type == "wayland":
        if shutil.which("hyprctl") and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return HyprlandBackend()

        if shutil.which("niri") and os.environ.get("NIRI_SOCKET"):
            return NiriBackend()

        if shutil.which("swaymsg") and os.environ.get("SWAYSOCK"):
            return SwayBackend()

        current_desktop = (
            os.environ.get("XDG_CURRENT_DESKTOP", "")
            + ":"
            + os.environ.get("DESKTOP_SESSION", "")
        ).lower()

        if ("kde" in current_desktop or "plasma" in current_desktop) and shutil.which("kdotool"):
            return KDotoolBackend()

        if shutil.which("wmctrl"):
            return X11Backend()

        return NullBackend()

    if shutil.which("wmctrl"):
        return X11Backend()

    raise BackendError(
        "Kein unterstützter Backend gefunden. Unterstützt: Hyprland, Niri, Sway, KDE/Wayland mit kdotool und X11/wmctrl."
    )


if __name__ == "__main__":
    lock_path = "/tmp/quickswitch.lock"
    lock_file = open(lock_path, "w")

    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)

    except BlockingIOError:
        sys.exit(0)

    try:
        backend = detect_backend()

    except BackendError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    app = QuickSwitchApp(backend)
    app.run()
