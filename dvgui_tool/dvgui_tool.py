#!/usr/bin/env python
# -*- coding: utf-8 -*-
# dvgui GUI OPEN TOOL (optimized)
# Python 2.6 / 2.7 / 3.x compatible. Standard library only (no pip).
#
# Optional environment variables (for testing on a fake tree):
#   DVGUI_HOME_ROOT   project root instead of /home
#   DVGUI_CMD_DIR     CommandFile root instead of /eda/clib/CommandFile
#   DVGUI_NO_RESTORE  set to 1 to skip restoring the last session on start
from __future__ import with_statement, unicode_literals
import os
import re
import shutil
import tarfile
import subprocess as sp
import threading
try:
    import ctypes
    import ctypes.util
except Exception:
    ctypes = None
import hashlib
import datetime
import time
try:
    import json
except ImportError:
    try:
        import simplejson as json
    except ImportError:
        json = None
try:
    import pwd
except ImportError:
    pwd = None
try:
    import Queue as _queue_mod
except ImportError:
    import queue as _queue_mod
try:
    import tkinter as tk
    import tkinter.filedialog as fd
    import tkinter.messagebox as mb
except ImportError:
    import Tkinter as tk
    import tkFileDialog as fd
    import tkMessageBox as mb

_get_curr_thread = getattr(threading, 'current_thread', getattr(threading, 'currentThread', None))

def _thread_is_alive(thread_obj):
    checker = getattr(thread_obj, 'is_alive', None)
    if checker is None:
        checker = getattr(thread_obj, 'isAlive', None)
    return bool(checker and checker())

MAIN_THREAD_ID = _get_curr_thread().ident
try:
    _unicode_type = unicode
    _byte_type = str
except NameError:
    _unicode_type = str
    _byte_type = bytes

def safe_unicode(obj):
    if obj is None:
        return ""
    if isinstance(obj, _unicode_type):
        return obj
    if isinstance(obj, _byte_type):
        for enc in ('utf-8', 'big5', 'cp950', 'latin1'):
            try:
                return obj.decode(enc)
            except Exception:
                pass
        return obj.decode('utf-8', 'replace')
    try:
        return _unicode_type(obj)
    except Exception:
        try:
            return safe_unicode(str(obj))
        except Exception:
            return "?"

def start_daemon_thread(func):
    t = threading.Thread(target=func)
    try:
        t.daemon = True
    except Exception:
        t.setDaemon(True)
    t.start()
    return t

# ---------------------------------------------------------------------------
# Robust text reading. Files on EDA servers can contain Big5/latin1 bytes;
# decoding everything to unicode prevents silent "file not parsed" failures.
# ---------------------------------------------------------------------------
_text_cache = {}
_TEXT_CACHE_MAX = 48

def _file_sig(path):
    try:
        st = os.stat(path)
        return (st.st_mtime, st.st_size)
    except Exception:
        return None

def read_text(path, max_bytes=None, tail=False, use_cache=True):
    """Return file content as unicode ('' on error). Cached by mtime/size."""
    if not path:
        return ""
    sig = _file_sig(path)
    if sig is None or not os.path.isfile(path):
        return ""
    key = (path, max_bytes, tail)
    if use_cache:
        hit = _text_cache.get(key)
        if hit and hit[0] == sig:
            return hit[1]
    data = None
    try:
        f = open(path, 'rb')
        try:
            if max_bytes and tail and sig[1] > max_bytes:
                f.seek(sig[1] - max_bytes)
                f.readline()
                data = f.read()
            elif max_bytes:
                data = f.read(max_bytes)
            else:
                data = f.read()
        finally:
            f.close()
    except Exception:
        return ""
    text = safe_unicode(data)
    if use_cache:
        if len(_text_cache) >= _TEXT_CACHE_MAX:
            _text_cache.clear()
        _text_cache[key] = (sig, text)
    return text

def read_lines(path, max_bytes=None, tail=False):
    return read_text(path, max_bytes=max_bytes, tail=tail).splitlines()

_pending_logs = []
_log_queue = _queue_mod.Queue()
BASE_CMD_DIR = os.environ.get("DVGUI_CMD_DIR", "/eda/clib/CommandFile")
BASE_FC_DIR = os.path.join(BASE_CMD_DIR, "ALL", "FOCAL_CHECK")
HOME_ROOT = os.environ.get("DVGUI_HOME_ROOT", "/home")
CWD_PARTS = [x for x in os.getcwd().replace('\\', '/').split('/') if x]
DEFAULT_WAIVED_JSON = os.path.expanduser("~/calibre_drc_waived.json")
NETLIST_EXTS = ('.cdl', '.sp', '.cir', '.net', '.spi', '.spice')
GARBAGE_DIRS = set(['.snapshot', '.snapshots', 'bak', 'backup', 'old', 'trash', 'tmp', 'temp',
                    'archive', 'archives', 'recycle', '.git', '.svn', 'dummy', 'junk'])
SIM_DIR_HINTS = ('sim', 'simulation', 'hspice', 'spectre', 'tb', 'testbench', 'measure', 'corner')

def home_path(*parts):
    return os.path.join(HOME_ROOT, *parts)

def get_current_username():
    try:
        if pwd and hasattr(os, 'getuid'):
            return pwd.getpwuid(os.getuid()).pw_name
    except Exception:
        pass
    try:
        return os.environ.get('USER') or os.environ.get('USERNAME') or (hasattr(os, 'getlogin') and os.getlogin()) or "unknown"
    except Exception:
        return "unknown"

def get_path_owner(path):
    if not path:
        return "-"
    try:
        if hasattr(os, 'lstat') and os.path.islink(path):
            st = os.lstat(path)
        elif os.path.exists(path):
            st = os.stat(path)
        else:
            return "-"
        if pwd:
            return pwd.getpwuid(st.st_uid).pw_name
        return str(st.st_uid)
    except Exception:
        return "-"

def path_owner_or_unknown(path):
    o = get_path_owner(path)
    return "unknown" if o in ("-", "") else o

# Personal workspace user: always the login user (the old code used the
# second segment of the start-up directory, which is wrong when the tool is
# started outside /home/<user>).
STARTUP_SECOND_SEG = get_current_username()

# ---------------------------------------------------------------------------
# Bitmap icons (XBM generated at runtime from ASCII art; no image files).
# ---------------------------------------------------------------------------
ICON_ART = {
    "undo": [
        "................",
        "....#...........",
        "...##...........",
        "..##########....",
        ".############...",
        "..##########.#..",
        "...##.......##..",
        "....#........##.",
        ".............##.",
        ".............##.",
        "............###.",
        "...###########..",
        "...##########...",
        "...#########....",
        "................",
        "................"],
    "fetch": [
        ".......##.......",
        ".......##.......",
        ".......##.......",
        ".......##.......",
        ".......##.......",
        "...#...##...#...",
        "....#..##..#....",
        ".....#.##.#.....",
        "......####......",
        ".......##.......",
        "................",
        "##............##",
        "##............##",
        "##............##",
        "################",
        "################"],
    "wand": [
        "..........#.....",
        ".........###....",
        "..........#.....",
        "....#...........",
        "...###......#...",
        "....#......###..",
        "............#...",
        ".........##.....",
        "........###.....",
        ".......###......",
        "......###.......",
        ".....###........",
        "....###.........",
        "...###..........",
        "..###...........",
        "..##............"],
    "folder": [
        "................",
        "................",
        ".#####..........",
        "#.....#.........",
        "#......#######..",
        "#.............#.",
        "#.############..",
        "#.#...........#.",
        "#.#...........#.",
        "##............#.",
        "#.............#.",
        "#.............#.",
        "###############.",
        "................",
        "................",
        "................"],
    "terminal": [
        "................",
        "###############.",
        "#.............#.",
        "###############.",
        "#.............#.",
        "#.#...........#.",
        "#..#..........#.",
        "#...#.........#.",
        "#..#..........#.",
        "#.#....####...#.",
        "#.............#.",
        "#.............#.",
        "###############.",
        "................",
        "................",
        "................"],
    "play": [
        "................",
        "...##...........",
        "...###..........",
        "...####.........",
        "...#####........",
        "...######.......",
        "...#######......",
        "...########.....",
        "...#######......",
        "...######.......",
        "...#####........",
        "...####.........",
        "...###..........",
        "...##...........",
        "................",
        "................"],
    "refresh": [
        "................",
        ".....#####......",
        "...##.....##.#..",
        "..#.........##..",
        ".#.........###..",
        ".#..............",
        "#...............",
        "#...............",
        "#.............#.",
        "#.............#.",
        ".#...........#..",
        ".###........#...",
        ".##........#....",
        ".#.##.....##....",
        ".....#####......",
        "................"],
    "check": [
        "................",
        "................",
        "..............#.",
        ".............##.",
        "............##..",
        "...........##...",
        "..........##....",
        "#........##.....",
        "##......##......",
        ".##....##.......",
        "..##..##........",
        "...####.........",
        "....##..........",
        "................",
        "................",
        "................"],
    "cross": [
        "................",
        "................",
        "..##.......##...",
        "...##.....##....",
        "....##...##.....",
        ".....##.##......",
        "......###.......",
        ".....##.##......",
        "....##...##.....",
        "...##.....##....",
        "..##.......##...",
        "................",
        "................",
        "................",
        "................",
        "................"],
    "eye": [
        "................",
        "................",
        "................",
        ".....######.....",
        "...##......##...",
        "..#....##....#..",
        ".#....####....#.",
        "#....######....#",
        ".#....####....#.",
        "..#....##....#..",
        "...##......##...",
        ".....######.....",
        "................",
        "................",
        "................",
        "................"],
    "copy": [
        "................",
        "#########.......",
        "#.......#.......",
        "#.......#.......",
        "#...#########...",
        "#...#.......#...",
        "#...#.......#...",
        "#...#.......#...",
        "#####.......#...",
        "....#.......#...",
        "....#.......#...",
        "....#.......#...",
        "....#########...",
        "................",
        "................",
        "................"],
    "file": [
        "................",
        "..#######.......",
        "..#.....##......",
        "..#.....#.#.....",
        "..#.....####....",
        "..#........#....",
        "..#.#####..#....",
        "..#........#....",
        "..#.#####..#....",
        "..#........#....",
        "..#.#####..#....",
        "..#........#....",
        "..##########....",
        "................",
        "................",
        "................"],
    "db": [
        "................",
        "...#########....",
        "..#.........#...",
        "..##.......##...",
        "..#.#######.#...",
        "..#.........#...",
        "..##.......##...",
        "..#.#######.#...",
        "..#.........#...",
        "..##.......##...",
        "..#.#######.#...",
        "..#.........#...",
        "...#########....",
        "................",
        "................",
        "................"],
    "chip": [
        "................",
        "...#.#.#.#.#....",
        "...#.#.#.#.#....",
        ".############...",
        ".#..........#...",
        "##..........##..",
        ".#..######..#...",
        "##..#....#..##..",
        ".#..#....#..#...",
        "##..######..##..",
        ".#..........#...",
        ".############...",
        "...#.#.#.#.#....",
        "...#.#.#.#.#....",
        "................",
        "................"],
    "search": [
        "................",
        "....#####.......",
        "...#.....#......",
        "..#.......#.....",
        "..#.......#.....",
        "..#.......#.....",
        "..#.......#.....",
        "...#.....#......",
        "....######......",
        ".........###....",
        "..........###...",
        "...........###..",
        "............##..",
        "................",
        "................",
        "................"],
    "gear": [
        "................",
        "......####......",
        "..##..#..#..##..",
        "..#.###..###.#..",
        "...#........#...",
        ".###...##...###.",
        ".#....#..#....#.",
        ".#....#..#....#.",
        ".###...##...###.",
        "...#........#...",
        "..#.###..###.#..",
        "..##..#..#..##..",
        "......####......",
        "................",
        "................",
        "................"],
    "text": [
        "................",
        ".##############.",
        ".#............#.",
        ".#.##########.#.",
        ".#............#.",
        ".#.########...#.",
        ".#............#.",
        ".#.##########.#.",
        ".#............#.",
        ".#.######.....#.",
        ".#............#.",
        ".##############.",
        "................",
        "................",
        "................",
        "................"],
    "shield": [
        "................",
        ".......##.......",
        "....###..###....",
        "..##........##..",
        "..#..........#..",
        "..#.......#..#..",
        "..#......##..#..",
        "..#.#...##...#..",
        "..#.##.##....#..",
        "...#.###....#...",
        "...#..#.....#...",
        "....#......#....",
        ".....##..##.....",
        ".......##.......",
        "................",
        "................"],
    "trash": [
        "................",
        "......####......",
        ".##############.",
        "................",
        "..############..",
        "..#..#..#..#.#..",
        "..#..#..#..#.#..",
        "..#..#..#..#.#..",
        "..#..#..#..#.#..",
        "..#..#..#..#.#..",
        "..#..#..#..#.#..",
        "..#..#..#..#.#..",
        "...##########...",
        "................",
        "................",
        "................"],
    "import": [
        "................",
        ".......##.......",
        ".......##.......",
        ".......##.......",
        ".......##.......",
        "....########....",
        ".....######.....",
        "......####......",
        ".......##.......",
        "................",
        ".#............#.",
        ".#............#.",
        ".##############.",
        "................",
        "................",
        "................"],
    "link": [
        "................",
        "................",
        "...######.......",
        "..#......#......",
        ".#........#.....",
        ".#....######....",
        ".#...#..#...#...",
        "..#..#..#...#...",
        "...######...#...",
        ".....#......#...",
        "......#....#....",
        ".......####.....",
        "................",
        "................",
        "................",
        "................"],
    "bolt": [
        "................",
        ".........###....",
        "........###.....",
        ".......###......",
        "......###.......",
        ".....########...",
        "........###.....",
        ".......###......",
        "......###.......",
        ".....###........",
        "....##..........",
        "...#............",
        "................",
        "................",
        "................",
        "................"],
    "up": [
        "................",
        ".......##.......",
        "......####......",
        ".....######.....",
        "....###..###....",
        "...###....###...",
        "..###......###..",
        ".......##.......",
        ".......##.......",
        ".......##.......",
        ".......##.......",
        ".......##.......",
        "................",
        "................",
        "................",
        "................"],
    "list": [
        "................",
        "................",
        ".##..##########.",
        ".##..##########.",
        "................",
        ".##..##########.",
        ".##..##########.",
        "................",
        ".##..##########.",
        ".##..##########.",
        "................",
        ".##..##########.",
        ".##..##########.",
        "................",
        "................",
        "................"],
    "clock": [
        "................",
        ".....######.....",
        "...##......##...",
        "..#....#.....#..",
        ".#.....#......#.",
        ".#.....#......#.",
        "#......#.......#",
        "#......#####...#",
        "#..............#",
        ".#............#.",
        ".#............#.",
        "..#..........#..",
        "...##......##...",
        ".....######.....",
        "................",
        "................"],
    "save": [
        "................",
        ".############...",
        ".#..#....#.##...",
        ".#..#....#..##..",
        ".#..######...#..",
        ".#...........#..",
        ".#.#########.#..",
        ".#.#.......#.#..",
        ".#.#.......#.#..",
        ".#.#.......#.#..",
        ".#.#.......#.#..",
        ".#############..",
        "................",
        "................",
        "................",
        "................"],
    "warn": [
        "................",
        ".......##.......",
        "......#..#......",
        "......#..#......",
        ".....#....#.....",
        ".....#.##.#.....",
        "....#..##..#....",
        "....#..##..#....",
        "...#...##...#...",
        "...#........#...",
        "..#....##....#..",
        "..#..........#..",
        ".##############.",
        "................",
        "................",
        "................"],
    "eraser": [
        "................",
        "..........##....",
        ".........#..#...",
        "........#....#..",
        ".......#....#...",
        "......#....#....",
        ".....#....#.....",
        "....###..#......",
        "...#####.#......",
        "..#######.......",
        "...#####........",
        "....###.........",
        "..############..",
        "................",
        "................",
        "................"],
}

_icon_cache = {}

def _art_to_xbm(rows, name="icon"):
    height = len(rows)
    width = max([len(r) for r in rows]) if rows else 16
    out = []
    for r in rows:
        r = r.ljust(width, '.')
        for byte_index in range((width + 7) // 8):
            value = 0
            for bit in range(8):
                col = byte_index * 8 + bit
                if col < width and r[col] == '#':
                    value |= (1 << bit)
            out.append("0x%02x" % value)
    return ("#define %s_width %d\n#define %s_height %d\nstatic unsigned char %s_bits[] = {\n%s};\n"
            % (name, width, name, height, name, ", ".join(out)))

def get_icon(name, fg="#FFFFFF"):
    """Return a cached tk.BitmapImage for the icon name, or None."""
    if not name or name not in ICON_ART:
        return None
    key = (name, fg)
    img = _icon_cache.get(key)
    if img is None:
        try:
            img = tk.BitmapImage(data=_art_to_xbm(ICON_ART[name], str(name)), foreground=fg)
        except Exception:
            img = None
        _icon_cache[key] = img
    return img

# Button text -> (icon, icon_only)
# Icons only where they carry meaning; plain text labels elsewhere.
_BUTTON_ICON_RULES = [
    (lambda t: t == "T", "terminal", True),
    (lambda t: t == "K", "folder", True),
    (lambda t: t == "Auto", "fetch", True),
    (lambda t: t == "List", "list", True),
    (lambda t: t == "Sync", "link", True),
    (lambda t: t in ("O", "scan", "scan.", "sleep"), "refresh", None),
    (lambda t: t.startswith("Delete Dirs"), "trash", False),
    (lambda t: t == "Smart" or t.startswith("Searching"), "search", False),
]

def _pick_icon_for_text(text):
    t = safe_unicode(text).strip()
    if not t:
        return None, False
    for rule, icon_name, icon_only in _BUTTON_ICON_RULES:
        try:
            if rule(t):
                if icon_only is None:
                    icon_only = len(t) <= 1
                return icon_name, icon_only
        except Exception:
            pass
    return None, False

def decorate_button(btn, icon_name=None, icon_only=None):
    """Attach a bitmap icon to a Tk button (keeps text unless icon_only)."""
    try:
        if btn.winfo_class() not in ("Button",):
            return
        if getattr(btn, "_icon_done", False):
            return
        text = btn.cget("text")
        if icon_name is None:
            icon_name, auto_only = _pick_icon_for_text(text)
            if icon_only is None:
                icon_only = auto_only
        if not icon_name:
            return
        fg = btn.cget("fg") or "#000000"
        if str(btn.cget("state")) == "disabled":
            fg = "#7F8C8D"
        img = get_icon(icon_name, fg)
        if img is None:
            return
        btn._icon_name = icon_name
        btn._icon_done = True
        if icon_only:
            btn.config(image=img, compound='none', width=18, padx=2)
        else:
            btn.config(image=img, compound='left', width=0)
    except Exception:
        pass

def recolor_button_icon(btn):
    """Recolor an existing icon after a fg/state change."""
    try:
        name = getattr(btn, "_icon_name", None)
        by_text = getattr(btn, "_icon_by_text", None)
        if by_text:
            name = by_text.get(safe_unicode(btn.cget("text")).strip(), name)
            btn._icon_name = name
        if not name:
            return
        fg = btn.cget("fg") or "#000000"
        if str(btn.cget("state")) == "disabled":
            fg = "#7F8C8D"
        img = get_icon(name, fg)
        if img is not None:
            btn.config(image=img)
    except Exception:
        pass

_AUTO_TIPS = {"T": u"開啟終端機 (Terminal) 於此路徑", "K": u"用檔案管理員 (Konqueror) 開啟此路徑",
              "...": u"瀏覽選擇檔案或資料夾"}

def auto_iconize(root_widget):
    """Walk a widget tree and decorate known buttons with bitmap icons."""
    stack = [root_widget]
    while stack:
        wdg = stack.pop()
        try:
            stack.extend(wdg.winfo_children())
        except Exception:
            continue
        try:
            if wdg.winfo_class() == "Button":
                txt = safe_unicode(wdg.cget("text")).strip()
                decorate_button(wdg)
                if txt in _AUTO_TIPS and getattr(wdg, '_tip', None) is None:
                    ToolTip(wdg, _AUTO_TIPS[txt])
        except Exception:
            pass

def _status_char_width(lbl):
    cw = getattr(lbl, "_char_width", None)
    if cw is None:
        try:
            cw = int(lbl.cget("width")) if not str(lbl.cget("image")) else 0
        except Exception:
            cw = 0
        lbl._char_width = cw
    return cw

def _status_pixel_width(lbl, text):
    """Pixel width = icon + max(reserved characters, actual text)."""
    try:
        font = lbl.cget("font")
        zero = int(lbl.tk.call("font", "measure", font, "0"))
        need = int(lbl.tk.call("font", "measure", font, safe_unicode(text) or " "))
    except Exception:
        zero, need = 8, 8 * len(text or " ")
    reserved = zero * max(_status_char_width(lbl), 3)
    return 20 + max(reserved, need)

_busy_tasks = {}
_busy_labels = {}
_busy_started = {}

def _busy_expire():
    now = time.time()
    for key in [k for k, t0 in list(_busy_started.items()) if now - t0 >= _BUSY_MAX_SECONDS]:
        log("> Search '%s' took too long - status reset" % _busy_tasks.get(key, key))
        busy_end(key)

def _label_is_busy(lbl):
    for lst in _busy_labels.values():
        if lbl in lst:
            return True
    return False

_BUSY_MAX_SECONDS = 90

def busy_begin(key, text, labels=()):
    """Show that a background search is running (top bar + status cells)."""
    _busy_tasks[key] = text
    _busy_labels[key] = list(labels)
    _busy_started[key] = time.time()
    try:
        w.after(int(_BUSY_MAX_SECONDS * 1000) + 500, _busy_expire)
    except Exception:
        pass
    for lbl in labels:
        try:
            status_label(lbl, "run", "Searching")
        except Exception:
            pass
    _refresh_busy()

def busy_end(key):
    _busy_tasks.pop(key, None)
    _busy_started.pop(key, None)
    had = _busy_labels.pop(key, None)
    _refresh_busy()
    if had:
        for fn in ("check_embed_statuses", "check_laker_all_statuses"):
            try:
                globals()[fn]()
            except Exception:
                pass

def _refresh_busy():
    lbl = globals().get("lbl_nav_loading")
    if lbl is None:
        return
    try:
        if _busy_tasks:
            lbl.config(text=" Searching: " + ", ".join(sorted(_busy_tasks.values())) + " ...",
                       image=get_icon("clock", "#F39C12") or "", compound='left')
        else:
            lbl.config(text="", image="", compound='none')
    except Exception:
        pass

def ask_choice(title, message, choices, kind="question", parent=None, default=0):
    """Modal choice dialog. choices: [(value, label, icon_name, color)].
    Every button carries a bitmap icon so the action is obvious."""
    parent = parent or globals().get("w")
    top = tk.Toplevel(parent)
    top.title(title or "")
    try:
        top.transient(parent)
    except Exception:
        pass
    top.resizable(False, False)
    result = [choices[-1][0]]
    body = tk.Frame(top, padx=16, pady=14)
    body.pack(fill='both', expand=True)
    bm_color = {"warning": "#D35400", "error": "#C0392B", "info": "#2980B9"}.get(kind, "#2980B9")
    tk.Label(body, bitmap=(kind if kind in ("question", "warning", "error", "info") else "question"),
             fg=bm_color).pack(side='left', anchor='n', padx=(0, 14))
    tk.Label(body, text=message, justify='left', anchor='w', wraplength=560,
             font=("Helvetica", 10)).pack(side='left', fill='both', expand=True)
    bar = tk.Frame(top, padx=12, pady=10)
    bar.pack(fill='x')
    buttons = []
    def choose(value):
        result[0] = value
        top.destroy()
    for value, label, icon, color in reversed(choices):
        b = tk.Button(bar, text=" " + label, compound='left', bg=color, fg="#FFFFFF",
                      activebackground=color, activeforeground="#FFFFFF",
                      font=("Helvetica", 9, "bold"), padx=10, pady=3,
                      command=lambda v=value: choose(v))
        img = get_icon(icon, "#FFFFFF") if icon else None
        if img:
            b.config(image=img)
        b._icon_done = True
        b.pack(side='right', padx=4)
        buttons.insert(0, b)
    top.bind("<Escape>", lambda e: choose(choices[-1][0]))
    top.bind("<Return>", lambda e: choose(choices[default][0]))
    top.protocol("WM_DELETE_WINDOW", lambda: choose(choices[-1][0]))
    try:
        top.update_idletasks()
        if parent is not None:
            x = parent.winfo_rootx() + max(0, (parent.winfo_width() - top.winfo_reqwidth()) // 2)
            y = parent.winfo_rooty() + max(0, (parent.winfo_height() - top.winfo_reqheight()) // 3)
            top.geometry("+%d+%d" % (x, y))
        top.wait_visibility()
        top.grab_set()
        buttons[default].focus_set()
    except Exception:
        pass
    top.wait_window()
    return result[0]

_DANGER_WORDS = ("delet", "overwrite", "warning", "remove", "invalid")

def _dialog_kind(title, message):
    t = (safe_unicode(title) + " " + safe_unicode(message)[:80]).lower()
    return "warning" if any([k in t for k in _DANGER_WORDS]) else "question"

def _icon_askyesno(title=None, message=None, **opts):
    kind = _dialog_kind(title, message)
    yes_color = "#C0392B" if kind == "warning" else "#27AE60"
    return ask_choice(title, message, [(True, "Yes", "check", yes_color), (False, "No", "cross", "#7F8C8D")],
                      kind=kind, parent=opts.get("parent")) is True

def _icon_askokcancel(title=None, message=None, **opts):
    return ask_choice(title, message, [(True, "OK", "check", "#27AE60"), (False, "Cancel", "cross", "#7F8C8D")],
                      kind=_dialog_kind(title, message), parent=opts.get("parent")) is True

mb.askyesno = _icon_askyesno
mb.askokcancel = _icon_askokcancel

def status_label(lbl, kind, text=""):
    """Status cell: built-in-style bitmap + short text.
    kind: ok, warn, err, new, same, none"""
    palette = {
        "ok": ("check", "#1E8449"), "same": ("check", "#1E8449"),
        "warn": ("warn", "#B7950B"), "new": ("warn", "#B7950B"),
        "err": ("cross", "#C0392B"), "run": ("clock", "#D35400"),
    }
    if kind in ("none", "err") and _label_is_busy(lbl):
        kind, text = "run", "Searching"
    try:
        if kind not in palette:
            lbl.config(text="", image="", compound='none')
            cw = _status_char_width(lbl)
            if cw:
                lbl.config(width=cw)
            return
        icon_name, color = palette[kind]
        img = get_icon(icon_name, color)
        lbl.config(text=text, fg=color, image=img or "", compound='left')
        if img:
            lbl.config(width=_status_pixel_width(lbl, text))
    except Exception:
        try:
            lbl.config(text=text)
        except Exception:
            pass

class ToolTip(object):
    def __init__(self, widget, text):
        self.widget = widget
        self.text = safe_unicode(text) if text else ""
        self.tip_window = None
        try:
            widget._tip = self
        except Exception:
            pass
        self.widget.bind("<Enter>", self.show_tip, "+")
        self.widget.bind("<Leave>", self.hide_tip, "+")
        self.widget.bind("<ButtonPress>", self.hide_tip, "+")

    def show_tip(self, event=None):
        if self.tip_window or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 20
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 2
            self.tip_window = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry("+%d+%d" % (x, y))
            label = tk.Label(tw, text=self.text, justify='left', background="#FFFFE1", relief='solid', borderwidth=1, font=("Helvetica", "9", "normal"))
            label.pack(ipadx=4, ipady=2)
        except Exception:
            self.tip_window = None

    def hide_tip(self, event=None):
        tw = self.tip_window
        self.tip_window = None
        if tw:
            try:
                tw.destroy()
            except Exception:
                pass

def set_fixed_wrap_width(widget, width):
    widget._fixed_wrap_width = int(width)
    return widget

def install_fixed_auto_wrap(frame, padx=2, pady=1):
    def reflow(event=None):
        try:
            children = [c for c in frame.winfo_children()]
            if not children:
                return
            width = event.width if event is not None else frame.winfo_width()
            if width <= 50:
                try:
                    width = frame.winfo_toplevel().winfo_width()
                except Exception:
                    width = 700
            if width <= 50:
                width = 700
            x_pos = 0
            y_pos = pady
            row_height = 0
            for child in children:
                item_width = getattr(child, "_fixed_wrap_width", child.winfo_reqwidth())
                item_height = max(1, child.winfo_reqheight())
                full_width = item_width + (padx * 2)
                if x_pos > 0 and x_pos + full_width > width:
                    x_pos = 0
                    y_pos += row_height + (pady * 2)
                    row_height = 0
                manager = child.winfo_manager()
                if manager == "pack":
                    child.pack_forget()
                elif manager == "grid":
                    child.grid_forget()
                child.place(x=x_pos + padx, y=y_pos, width=item_width, height=item_height)
                x_pos += full_width
                row_height = max(row_height, item_height)
            total_height = y_pos + row_height + pady if children else 1
            frame.config(height=total_height)
            frame.pack_propagate(False)
        except tk.TclError:
            pass
    frame._fixed_auto_wrap_reflow = reflow
    frame.bind("<Configure>", reflow)
    frame.after(50, reflow)
    return reflow

def refresh_fixed_auto_wrap(frame):
    reflow = getattr(frame, "_fixed_auto_wrap_reflow", None)
    if reflow is not None:
        frame.after_idle(reflow)

_debounce_timers = {}

def debounce(key, delay_ms, func, *args, **kwargs):
    try:
        if key in _debounce_timers:
            timer_id = _debounce_timers.pop(key)
            if 'w' in globals() and w:
                w.after_cancel(timer_id)
    except Exception:
        pass
    def _wrapper():
        _debounce_timers.pop(key, None)
        try:
            func(*args, **kwargs)
        except Exception as err:
            log("> Debounced func error (%s): %s" % (key, safe_unicode(err)))
    try:
        if 'w' in globals() and w:
            _debounce_timers[key] = w.after(delay_ms, _wrapper)
        else:
            func(*args, **kwargs)
    except Exception:
        func(*args, **kwargs)

def cancel_all_debounces():
    global _debounce_timers
    if 'stop_block_health_monitor' in globals():
        try:
            stop_block_health_monitor()
        except Exception:
            pass
    if 'w' in globals() and w:
        for key, timer_id in list(_debounce_timers.items()):
            try:
                w.after_cancel(timer_id)
            except Exception:
                pass
    _debounce_timers = {}

# ---------------------------------------------------------------------------
# Auto-fill guard. Prevents trace callbacks from cascading into each other
# and remembers which values were auto-filled so manual edits are respected.
# ---------------------------------------------------------------------------
_auto_fill_depth = [0]
_auto_values = {}

class AutoFill(object):
    def __enter__(self):
        _auto_fill_depth[0] += 1
        return self
    def __exit__(self, exc_type, exc, tb):
        _auto_fill_depth[0] -= 1
        return False

def is_auto_filling():
    return _auto_fill_depth[0] > 0

def auto_set(var, value, key=None, force=False):
    """Set a Tk variable from automation. Respects manual user edits unless
    force=True: a non-empty value that differs from what automation last set
    is treated as user-specified and kept."""
    k = key or str(var)
    cur = safe_unicode(var.get()).strip()
    last = _auto_values.get(k)
    user_owned = bool(cur) and last is not None and cur != last
    if user_owned and not force:
        return False
    if cur and last is None and not force:
        # Value existed before automation ever touched it (CFG load / typing).
        cur_path = resolve_path(cur)
        if os.path.exists(cur_path) and os.path.isfile(cur_path):
            return False
    with AutoFill():
        var.set(value)
    _auto_values[k] = safe_unicode(value).strip()
    return True

def mark_user_value(var, key=None):
    _auto_values.pop(key or str(var), None)

def resolve_path(p, base_dir=None):
    p_str = safe_unicode(p or "").strip().replace("\\", "/")
    if not p_str:
        return ""
    # Strip surrounding quotes copied from shells/CFG files.
    if len(p_str) >= 2 and p_str[0] == p_str[-1] and p_str[0] in ('"', "'"):
        p_str = p_str[1:-1].strip()
    if p_str.startswith("~"):
        p_str = os.path.expanduser(p_str)
    if "$" in p_str:
        p_str = os.path.expandvars(p_str)
    # Some CFG files contain a Windows drive prefix before a Linux /home path.
    home_pos = p_str.lower().find("/home/")
    if home_pos > 0:
        linux_path = p_str[home_pos:]
        if os.path.isfile(linux_path) or os.path.isdir(linux_path):
            p_str = linux_path
    if not os.path.isabs(p_str):
        d_str = base_dir
        if d_str is None:
            try:
                d_str = de_var.get().strip()
            except Exception:
                d_str = ""
        if d_str:
            return os.path.normpath(os.path.join(d_str, p_str))
    return p_str

def list_dir_safe(path):
    try:
        return [safe_unicode(x) for x in os.listdir(path)]
    except Exception:
        return []

def get_subdirs(path):
    if not path or not os.path.isdir(path):
        return [""]
    dirs = [d for d in list_dir_safe(path) if not d.startswith('.') and os.path.isdir(os.path.join(path, d))]
    return sorted(dirs) if dirs else [""]

def get_dvgui_files(path):
    if not path or not os.path.isdir(path):
        return [""]
    files = [f for f in list_dir_safe(path) if f.lower().endswith('.dvgui') and os.path.isfile(os.path.join(path, f))]
    return sorted(files) if files else [""]

def get_p_path():
    f = var_f.get()
    return os.path.join(BASE_CMD_DIR, f) if f else ""

def get_t_path():
    f, p = var_f.get(), var_p.get()
    return os.path.join(BASE_CMD_DIR, f, p) if (f and p) else ""

def get_c_path():
    f, p, t = var_f.get(), var_p.get(), var_t.get()
    return os.path.join(BASE_CMD_DIR, f, p, t) if (f and p and t) else ""

def get_comfile_dir():
    f, p, t, c = var_f.get(), var_p.get(), var_t.get(), var_c.get()
    return os.path.join(BASE_CMD_DIR, f, p, t, c) if (f and p and t and c) else ""

def get_fc_path():
    f = var_f.get()
    return os.path.join(BASE_FC_DIR, f) if f else ""

def get_m_opts():
    com_path = get_comfile_dir()
    c_files = get_dvgui_files(com_path)
    m_set = set()
    for f in c_files:
        match = re.search(r'1p\d+m', f, re.IGNORECASE)
        if match:
            m_set.add(match.group(0).lower())
    opts = sorted(list(m_set))
    return opts if opts else [""]

def sort_candidates_by_closeness(candidates, current_text):
    if not candidates:
        return [""]
    clean_candidates = [c for c in candidates if c]
    if not clean_candidates:
        return [""]
    kw = current_text.strip().lower()
    if not kw:
        return sorted(clean_candidates, key=lambda x: x.lower())
    def score_item(item):
        item_lower = item.lower()
        if item_lower == kw:
            return 1000
        if item_lower.startswith(kw):
            return 800 - len(item_lower)
        if kw in item_lower:
            return 500 - item_lower.find(kw) - len(item_lower)
        return sum(1 for char in kw if char in item_lower)
    return sorted(clean_candidates, key=lambda x: (-score_item(x), x.lower()))

def update_option_menu(om, var, choices, default_val=None):
    if om is None:
        return
    menu = om['menu']
    menu.delete(0, 'end')
    choices = choices or [""]
    selected = default_val if default_val in choices else choices[0]
    for c in choices:
        menu.add_command(label=c, command=tk._setit(var, c))
    if var.get() != selected:
        var.set(selected)

def update_smart_option_menu(om, var, choices, current_text=""):
    if om is None:
        return
    menu = om['menu']
    menu.delete(0, 'end')
    sorted_choices = sort_candidates_by_closeness(choices, current_text)
    for c in sorted_choices:
        menu.add_command(label=c, command=lambda val=c: var.set(val))

def s_t(opts, cur):
    if not smart_var.get():
        return cur
    if cur in opts and cur:
        return cur
    for o in opts:
        if "hv" in o.lower():
            return o
    return cur

def s_fc(opts, cur):
    if not smart_var.get():
        return cur
    p_val = var_p.get().lower()
    c_val = var_c.get().lower()
    c_digits = [char for char in c_val if char.isdigit()]
    best_match = cur
    best_score = -1
    for o in opts:
        ol = o.lower()
        score = 0
        if p_val and p_val in ol:
            score += 10
        for digit in c_digits:
            if digit in ol:
                score += 2
        if score > best_score and score > 0:
            best_score = score
            best_match = o
    return best_match

# ---------------------------------------------------------------------------
# Thread-safe logging: worker threads only push into a Queue; the Tk main
# loop drains it (Tkinter is not thread-safe on Python 2).
# ---------------------------------------------------------------------------
def _is_main_thread():
    try:
        return _get_curr_thread().ident == MAIN_THREAD_ID
    except Exception:
        return True

def _append_log_text(u_msg):
    if 'tt' in globals() and tt:
        try:
            tt.config(state='normal')
            tt.insert('end', u_msg + '\n')
            lines = int(tt.index('end-1c').split('.')[0])
            if lines > 3000:
                tt.delete('1.0', '%d.0' % (lines - 2500))
            tt.config(state='disabled')
            tt.see('end')
        except Exception:
            pass
    else:
        _pending_logs.append(u_msg)

def log(m):
    u_msg = safe_unicode(m)
    if _is_main_thread():
        _append_log_text(u_msg)
    else:
        _log_queue.put(u_msg)

_main_task_queue = _queue_mod.Queue()

_ctx_local = threading.local()
_SNAPSHOT_VARS = ("project_var", "block_var", "de_var", "rd_name_var", "dir_mode_var",
                  "var_src_path", "var_layout_path", "var_pwr_tcl", "var_pwr_tcl_drc",
                  "vm_time_correction_var", "show_vm_md5_var", "mode_var",
                  "var_f", "var_p", "var_t", "var_c", "var_m", "auto_load_cfg_var", "auto_run_var")

def ui_val(name):
    """Value of a Tk variable by global name. Worker threads read the snapshot
    taken on the UI thread (Tk must never be touched from a worker)."""
    snap = getattr(_ctx_local, 'snap', None)
    if snap is None and not _is_main_thread():
        snap = _ui_snapshot_global  # refreshed by the UI thread every 80 ms
    if snap is not None:
        return snap.get(name, "")
    var = globals().get(name)
    try:
        return safe_unicode(var.get()) if var is not None else ""
    except Exception:
        return ""

_ui_snapshot_global = {}

def capture_ui_snapshot():
    return dict([(n, ui_val(n)) for n in _SNAPSHOT_VARS])

def run_in_background(snapshot, work, done=None):
    """Run work() in a thread with snapshot as its UI view; done(result) on UI thread."""
    def runner():
        _ctx_local.snap = snapshot
        try:
            res = work()
        except Exception as e:
            log("> Background task error: " + safe_unicode(e))
            res = None
        if done is not None:
            run_on_main(done, res)
    start_daemon_thread(runner)

def run_on_main(func, *args):
    """Schedule func(*args) on the Tk main thread (safe from any thread)."""
    if _is_main_thread():
        try:
            func(*args)
        except Exception as e:
            log("> UI task error: " + safe_unicode(e))
    else:
        _main_task_queue.put((func, args))

def _drain_queues():
    global _ui_snapshot_global
    try:
        _ui_snapshot_global = capture_ui_snapshot()
    except Exception:
        pass
    try:
        for _i in range(200):
            _append_log_text(_log_queue.get_nowait())
    except Exception:
        pass
    try:
        for _i in range(50):
            func, args = _main_task_queue.get_nowait()
            try:
                func(*args)
            except Exception as e:
                _append_log_text("> UI task error: " + safe_unicode(e))
    except Exception:
        pass
    try:
        w.after(80, _drain_queues)
    except Exception:
        pass

def clear_log():
    global _pending_logs
    _pending_logs = []
    if 'tt' in globals() and tt:
        try:
            tt.config(state='normal')
            tt.delete('1.0', 'end')
            tt.config(state='disabled')
        except Exception:
            pass

def update_quick_select_candidates(entry_widget, candidates):
    for w_child in f_quick_select.winfo_children():
        w_child.destroy()
    if not candidates:
        lbl_hint = tk.Label(f_quick_select, text="Hint: <Tab> auto-complete | <Up>/<Down> history", fg="#7F8C8D", bg="black", font=("Helvetica", 9))
        lbl_hint.pack(side='left', padx=5)
        return
    lbl_prefix = tk.Label(f_quick_select, text="Quick Select:", fg="#F39C12", bg="black", font=("Helvetica", 9, "bold"))
    lbl_prefix.pack(side='left', padx=(2, 4))
    for cand in candidates[:8]:
        disp_name = os.path.basename(cand.rstrip('/')) or cand
        is_dir = cand.endswith('/')
        btn = tk.Button(f_quick_select, text=disp_name, bg="#34495E", fg="#FFFFFF", activebackground="#2980B9", activeforeground="#FFFFFF", font=("Helvetica", 8, "bold"), bd=1, padx=3, pady=0)
        img = get_icon("folder" if is_dir else "file", "#FFFFFF")
        if img is not None:
            btn.config(image=img, compound='left')
        def make_cmd(c=cand):
            entry_widget.delete(0, 'end')
            entry_widget.insert(0, c)
            update_quick_select_candidates(entry_widget, [])
            entry_widget.focus_set()
            entry_widget.icursor('end')
        btn.config(command=make_cmd)
        btn.pack(side='left', padx=2)

def extract_rd_from_source_path(sp_path):
    if not sp_path:
        return ""
    parts = [x for x in sp_path.replace('\\', '/').split('/') if x]
    for i, part in enumerate(parts):
        if part.upper() == "FROM_DESIGN" and i + 1 < len(parts):
            return parts[i + 1]
    return ""

def update_rd_from_source_path():
    for path_var in [var_src_path, var_pwr_tcl, var_pwr_tcl_drc]:
        rd = extract_rd_from_source_path(resolve_path(path_var.get()))
        if rd:
            if rd_name_var.get() != rd:
                rd_name_var.set(rd)
                log("> Set RD_NAME from SOURCE PATH: " + rd)
            return True
    return False

def auto_complete_path(curr_text):
    curr_text = curr_text.strip()
    if curr_text.startswith('~'):
        curr_text = os.path.expanduser(curr_text)
    if not curr_text:
        dirname, prefix = ".", ""
    else:
        if os.path.isdir(curr_text) and not curr_text.endswith('/'):
            curr_text += '/'
        dirname, prefix = os.path.split(curr_text)
        if not dirname:
            dirname = "."
    if not os.path.isdir(dirname):
        return []
    entries = [e for e in list_dir_safe(dirname) if not e.startswith('.')]
    matches = sorted([os.path.join(dirname, e) for e in entries if e.lower().startswith(prefix.lower())])
    return [m + '/' if os.path.isdir(m) else m for m in matches]

def _auto_complete_dir(base_dir, prefix):
    if not os.path.isdir(base_dir):
        return []
    dirs = [d for d in list_dir_safe(base_dir) if not d.startswith('.') and os.path.isdir(os.path.join(base_dir, d))]
    return sorted([d for d in dirs if d.lower().startswith(prefix)])

def is_project_name(name):
    return bool(name) and os.path.isdir(home_path(name, "HARD_MACROS"))

def auto_complete_proj(curr_text):
    prefix = curr_text.strip().lower()
    return [d for d in _auto_complete_dir(HOME_ROOT, prefix) if is_project_name(d)]

def auto_complete_block(curr_text):
    p = project_var.get().strip()
    if not p:
        return []
    return _auto_complete_dir(home_path(p, "HARD_MACROS"), curr_text.strip().lower())

def auto_complete_rd(curr_text):
    p = project_var.get().strip()
    if not p:
        return []
    return _auto_complete_dir(home_path(p, "FROM_DESIGN"), curr_text.strip().lower())

def attach_tab_completion(entry_widget, getter_func):
    def on_tab(event):
        val = entry_widget.get()
        candidates = getter_func(val)
        if not candidates:
            update_quick_select_candidates(entry_widget, [])
            return "break"
        if len(candidates) == 1:
            entry_widget.delete(0, 'end')
            entry_widget.insert(0, candidates[0])
            update_quick_select_candidates(entry_widget, [])
        else:
            cp = os.path.commonprefix(candidates)
            if len(cp) > len(val):
                entry_widget.delete(0, 'end')
                entry_widget.insert(0, cp)
            update_quick_select_candidates(entry_widget, candidates)
        entry_widget.icursor('end')
        return "break"
    def on_focus_in(event):
        update_quick_select_candidates(entry_widget, [])
    entry_widget.bind("<Tab>", on_tab)
    entry_widget.bind("<FocusIn>", on_focus_in, "+")

DEFAULT_HISTORY_FILE = os.path.expanduser("~/.dvgui_history.json")

def get_history_file_path():
    try:
        home_dir = os.path.dirname(DEFAULT_HISTORY_FILE)
        if home_dir and os.path.isdir(home_dir) and os.access(home_dir, os.W_OK):
            return DEFAULT_HISTORY_FILE
    except Exception:
        pass
    try:
        return os.path.join(os.getcwd(), ".dvgui_history.json")
    except Exception:
        return ".dvgui_history.json"

_cached_input_history = None

def load_input_history():
    global _cached_input_history
    if _cached_input_history is not None:
        return _cached_input_history
    _cached_input_history = {}
    if not json:
        return _cached_input_history
    target = get_history_file_path()
    if os.path.isfile(target):
        try:
            data = json.loads(read_text(target, use_cache=False) or "{}")
            if isinstance(data, dict):
                _cached_input_history = data
        except Exception as e:
            log("> Load history error: " + safe_unicode(e))
    return _cached_input_history

def _write_history_file():
    if not json:
        return
    target = get_history_file_path()
    tmp = target + ".tmp"
    try:
        f = open(tmp, 'w')
        try:
            json.dump(load_input_history(), f, indent=2)
        finally:
            f.close()
        os.rename(tmp, target)
    except Exception as e:
        log("> Save history error: " + safe_unicode(e))

def save_input_history_entry(field_key, value, max_entries=50, write=True):
    if not json or not field_key:
        return
    val = safe_unicode(value or "").strip()
    if not val:
        return
    history = load_input_history()
    entries = history.get(field_key, [])
    if not isinstance(entries, list):
        entries = []
    if entries and entries[-1] == val:
        return
    new_entries = [item for item in entries if item != val]
    new_entries.append(val)
    history[field_key] = new_entries[-max_entries:]
    if write:
        _write_history_file()

SESSION_KEYS = ("dir_mode", "project", "block", "folders", "layout_path", "layout_pri", "src_path",
                "src_pri", "pwr_tcl", "pwr_tcl_drc", "foundry", "process", "proctype", "condition")

def save_session_state():
    """Remember the last session so the next start restores it."""
    if not json:
        return
    try:
        hist = load_input_history()
        hist["_session"] = {
            "dir_mode": dir_mode_var.get(), "project": project_var.get().strip(),
            "block": block_var.get().strip(), "folders": fe.get().strip(),
            "layout_path": var_layout_path.get().strip(), "layout_pri": var_layout_pri.get().strip(),
            "src_path": var_src_path.get().strip(), "src_pri": var_src_pri.get().strip(),
            "pwr_tcl": var_pwr_tcl.get().strip(), "pwr_tcl_drc": var_pwr_tcl_drc.get().strip(),
            "foundry": var_f.get(), "process": var_p.get(), "proctype": var_t.get(), "condition": var_c.get(),
            "dir": de_var.get().strip(),
        }
        _write_history_file()
    except Exception:
        pass

def save_all_current_inputs_to_history():
    try:
        pairs = (("dir", de_var), ("project", project_var), ("block", block_var))
        for key, var in pairs:
            save_input_history_entry(key, var.get(), write=False)
        save_input_history_entry("folders", fe.get(), write=False)
        save_input_history_entry("cmd", te.get(), write=False)
        save_session_state()
    except Exception:
        pass

class EntryHistoryNavigator(object):
    _IGNORE_KEYS = set([
        'Up', 'Down', 'Left', 'Right', 'Home', 'End', 'Prior', 'Next',
        'Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R',
        'Caps_Lock', 'Tab', 'ISO_Left_Tab', 'Escape', 'Return'
    ])
    def __init__(self, entry_widget, str_var, field_key, on_change_callback=None):
        self.widget = entry_widget
        self.str_var = str_var
        self.field_key = field_key
        self.on_change_callback = on_change_callback
        self.history_index = None
        self.draft = None
        self.widget.bind("<Up>", self.on_up)
        self.widget.bind("<Down>", self.on_down)
        self.widget.bind("<Escape>", self.on_escape)
        self.widget.bind("<Return>", self.on_return, "+")
        self.widget.bind("<FocusOut>", self.on_focus_out, "+")
        self.widget.bind("<KeyPress>", self.on_key_press, "+")

    def _set_value(self, val):
        self.widget.delete(0, 'end')
        self.widget.insert(0, val)
        if self.str_var is not None and self.str_var.get() != val:
            self.str_var.set(val)
        self.widget.icursor('end')
        if self.on_change_callback:
            try:
                self.on_change_callback()
            except Exception:
                pass

    def on_up(self, event):
        hist = load_input_history().get(self.field_key, [])
        if not hist:
            return "break"
        curr = self.widget.get()
        if self.history_index is None:
            self.draft = curr
            idx = len(hist) - 1
            if curr.strip() == hist[idx].strip() and idx > 0:
                idx -= 1
            self.history_index = idx
        elif self.history_index > 0:
            self.history_index -= 1
        self._set_value(hist[self.history_index])
        return "break"

    def on_down(self, event):
        if self.history_index is None:
            return "break"
        hist = load_input_history().get(self.field_key, [])
        if self.history_index < len(hist) - 1:
            self.history_index += 1
            self._set_value(hist[self.history_index])
        else:
            self.history_index = None
            if self.draft is not None:
                self._set_value(self.draft)
                self.draft = None
        return "break"

    def on_escape(self, event):
        if self.history_index is not None:
            if self.draft is not None:
                self._set_value(self.draft)
            self.history_index = None
            self.draft = None
            return "break"

    def on_return(self, event):
        save_input_history_entry(self.field_key, self.widget.get())
        self.history_index = None
        self.draft = None

    def on_focus_out(self, event):
        save_input_history_entry(self.field_key, self.widget.get())
        self.history_index = None
        self.draft = None

    def on_key_press(self, event):
        if event.keysym in self._IGNORE_KEYS:
            return
        if self.history_index is not None:
            self.history_index = None
            self.draft = None

def attach_entry_history(entry_widget, str_var, field_key, on_change_callback=None):
    return EntryHistoryNavigator(entry_widget, str_var, field_key, on_change_callback)

def view_file_content(path, title_prefix):
    file_path = resolve_path(path)
    if not file_path or not os.path.isfile(file_path):
        log("> Error: File not found: " + safe_unicode(file_path))
        mb.showwarning("View", "File not found:\n" + safe_unicode(file_path or "-"))
        return
    open_report_viewer(file_path, title_prefix)

# ---------------------------------------------------------------------------
# CDL / SPICE netlist helpers (cached, case-insensitive, '+' continuation)
# ---------------------------------------------------------------------------
_cdl_cache = {}
_subckt_cache = {}

def read_cdl_lines_flattened(resolved_path):
    if not resolved_path or not os.path.isfile(resolved_path):
        return []
    sig = _file_sig(resolved_path)
    hit = _cdl_cache.get(resolved_path)
    if hit and hit[0] == sig:
        return hit[1]
    flattened = []
    n_line = 0
    for line in read_text(resolved_path, use_cache=False).splitlines():
        n_line += 1
        _yield_gil(n_line)
        line_s = line.strip()
        if line_s.startswith('+'):
            if flattened:
                flattened[-1] = flattened[-1] + " " + line_s[1:].strip()
            else:
                flattened.append(line_s[1:].strip())
        else:
            flattened.append(line_s)
    if len(_cdl_cache) > 8:
        _cdl_cache.clear()
    _cdl_cache[resolved_path] = (sig, flattened)
    return flattened

def _strip_inline_comment(line_s):
    for marker in (' $', '\t$', ' ;'):
        pos = line_s.find(marker)
        if pos >= 0:
            line_s = line_s[:pos]
    return line_s.strip()

def _netlist_index(resolved):
    """Return (subckt_list, instantiated_lower_set) for a netlist, cached."""
    if not resolved or not os.path.isfile(resolved):
        return [], set()
    sig = _file_sig(resolved)
    hit = _subckt_cache.get(resolved)
    if hit and hit[0] == sig:
        return hit[1], hit[2]
    subckts = []
    seen = set()
    instantiated = set()
    n_line = 0
    for raw in read_cdl_lines_flattened(resolved):
        n_line += 1
        _yield_gil(n_line)
        ls = _strip_inline_comment(raw)
        if not ls or ls.startswith('*'):
            continue
        low = ls.lower()
        if low.startswith('.subckt'):
            parts = ls.split()
            if len(parts) > 1 and parts[1].lower() not in seen:
                seen.add(parts[1].lower())
                subckts.append(parts[1])
        elif low[0] == 'x':
            tokens = [p for p in ls.split() if '=' not in p and p != '/']
            if len(tokens) > 1:
                instantiated.add(tokens[-1].lstrip('/').lower())
    if len(_subckt_cache) > 16:
        _subckt_cache.clear()
    _subckt_cache[resolved] = (sig, subckts, instantiated)
    return subckts, instantiated

def parse_cdl_subckts(file_path):
    subckts, _inst = _netlist_index(resolve_path(file_path))
    return sorted(subckts, key=lambda s: s.lower())

def _yield_gil(counter, every=20000):
    """Let the UI thread run during long loops in worker threads."""
    if counter % every == 0 and not _is_main_thread():
        time.sleep(0.001)

def quick_has_subckt(file_path, cell_name, chunk=4 * 1024 * 1024):
    """Fast streaming check for '.SUBCKT <cell>' without parsing the netlist."""
    if not cell_name or not file_path or not os.path.isfile(file_path):
        return False
    try:
        cell_b = cell_name.strip().encode('utf-8')
    except Exception:
        return False
    pat = re.compile(br'(?im)^[ \t]*\.subckt[ \t]+' + re.escape(cell_b) + br'(?=[\s(]|$)')
    tail = b''
    f = None
    try:
        f = open(file_path, 'rb')
        while True:
            data = f.read(chunk)
            if not data:
                return False
            buf = tail + data
            if pat.search(buf):
                return True
            nl = buf.rfind(b'\n')
            tail = buf[nl + 1:] if nl >= 0 else buf[-4096:]
            if not _is_main_thread():
                time.sleep(0.001)
    except Exception:
        return False
    finally:
        if f:
            f.close()

def cdl_has_subckt(file_path, cell_name):
    if not cell_name:
        return False
    cl = cell_name.strip().lower()
    return cl in set([s.lower() for s in parse_cdl_subckts(file_path)])

def match_subckt_name(file_path, cell_name):
    """Return the subckt name with the netlist's own letter case."""
    cl = (cell_name or "").strip().lower()
    for s in parse_cdl_subckts(file_path):
        if s.lower() == cl:
            return s
    return ""

def parse_cdl_cell_nets(file_path, cell_name):
    resolved = resolve_path(file_path)
    lines = read_cdl_lines_flattened(resolved)
    if not lines or not cell_name:
        return []
    nets = set()
    in_subckt = False
    for line_s in lines:
        if not line_s or line_s.startswith('*'):
            continue
        low = line_s.lower()
        if low.startswith('.subckt'):
            parts = line_s.split()
            if len(parts) > 1 and parts[1].lower() == cell_name.lower():
                in_subckt = True
                for p in parts[2:]:
                    if '=' not in p:
                        nets.add(p)
            else:
                in_subckt = False
        elif low.startswith('.ends'):
            in_subckt = False
        elif in_subckt:
            parts = _strip_inline_comment(line_s).split()
            for p in parts[1:]:
                if '=' not in p and not p.startswith('/') and len(p) < 35:
                    nets.add(p)
    return sorted(list(nets))

def get_top_subckt(file_path, prefer_name=""):
    resolved = resolve_path(file_path)
    subckts, instantiated = _netlist_index(resolved)
    if not subckts:
        return ""
    if prefer_name:
        m = match_subckt_name(resolved, prefer_name)
        if m:
            return m
    candidates = [s for s in subckts if s.lower() not in instantiated]
    return candidates[-1] if candidates else subckts[-1]

def fill_top_cell(force=False):
    global _syncing_pri
    sp_path = resolve_path(var_src_path.get())
    blk = block_var.get().strip() if 'block_var' in globals() else ""
    top_cell = get_top_subckt(sp_path, prefer_name=blk)
    if not top_cell:
        return
    def _can_auto(var, key):
        cur = var.get().strip()
        return (not cur) or (_auto_values.get(key) == cur)
    _syncing_pri = True
    try:
        if force or _can_auto(var_src_pri, "src_pri"):
            var_src_pri.set(top_cell)
            _auto_values["src_pri"] = top_cell
        if sync_pri_active or force or _can_auto(var_layout_pri, "layout_pri"):
            var_layout_pri.set(top_cell)
            _auto_values["layout_pri"] = top_cell
    finally:
        _syncing_pri = False

def toggle_sync_pri():
    global sync_pri_active, _syncing_pri
    sync_pri_active = not sync_pri_active
    if sync_pri_active:
        btn_sync_pri.config(bg="#4A7C59", fg="#FFFFFF", activebackground="#4A7C59", activeforeground="#FFFFFF")
        _syncing_pri = True
        var_layout_pri.set(var_src_pri.get())
        _syncing_pri = False
    else:
        btn_sync_pri.config(bg="#d9d9d9", fg="#000000", activebackground="#ECECEC", activeforeground="#000000")
    recolor_button_icon(btn_sync_pri)

def on_src_pri_change(*args):
    global _syncing_pri
    debounce("embed_status", 200, check_embed_statuses)
    if sync_pri_active and not _syncing_pri:
        _syncing_pri = True
        var_layout_pri.set(var_src_pri.get())
        _syncing_pri = False

def on_layout_pri_change(*args):
    global _syncing_pri
    debounce("embed_status", 200, check_embed_statuses)
    if sync_pri_active and not _syncing_pri:
        _syncing_pri = True
        var_src_pri.set(var_layout_pri.get())
        _syncing_pri = False

def open_list_picker(title, items, on_pick, prompt="Search:", geometry="420x460"):
    """Generic searchable list picker (Enter / double-click to choose)."""
    top = tk.Toplevel(w)
    top.title(title)
    top.geometry(geometry)
    top.bind("<Escape>", lambda e: top.destroy())
    f_search = tk.Frame(top)
    f_search.pack(fill='x', padx=5, pady=5)
    lbl = tk.Label(f_search, text=prompt, image=get_icon("search", "#2C3E50") or "", compound='left')
    lbl.pack(side='left')
    search_var = tk.StringVar()
    entry_search = tk.Entry(f_search, textvariable=search_var)
    entry_search.pack(side='left', fill='x', expand=True, padx=5)
    f_list = tk.Frame(top)
    f_list.pack(fill='both', expand=True, padx=5, pady=5)
    sb = tk.Scrollbar(f_list)
    sb.pack(side='right', fill='y')
    lb = tk.Listbox(f_list, yscrollcommand=sb.set, selectmode='single', exportselection=False, font=("Courier", 9))
    lb.pack(side='left', fill='both', expand=True)
    sb.config(command=lb.yview)
    lbl_count = tk.Label(top, text="", fg="#7F8C8D")
    lbl_count.pack(anchor='w', padx=6)
    def update_list(*args):
        kw = search_var.get().lower()
        lb.delete(0, 'end')
        n = 0
        for c in items:
            if kw in c.lower():
                lb.insert('end', c)
                n += 1
        lbl_count.config(text="%d / %d" % (n, len(items)))
        if n:
            lb.selection_set(0)
    search_var.trace('w', update_list)
    update_list()
    def confirm_selection(event=None):
        sel = lb.curselection()
        if sel:
            chosen = lb.get(int(sel[0]))
            top.destroy()
            on_pick(chosen)
    lb.bind('<Double-Button-1>', confirm_selection)
    lb.bind('<Return>', confirm_selection)
    entry_search.bind('<Return>', confirm_selection)
    entry_search.bind('<Down>', lambda e: (lb.focus_set(), "break"))
    btn_ok = tk.Button(top, text="Choose Selected", command=confirm_selection, bg="#27AE60", fg="#FFFFFF")
    btn_ok.pack(fill='x', padx=5, pady=5)
    entry_search.focus_set()
    return top

def open_cell_picker(on_pick=None):
    resolved = resolve_path(var_src_path.get().strip())
    if not resolved or not os.path.isfile(resolved):
        log("> Error: SOURCE PATH file not found!")
        mb.showwarning("Get Cell", "SOURCE PATH file not found.")
        return
    cells = parse_cdl_subckts(resolved)
    if not cells:
        log("> No .SUBCKT found in SOURCE file.")
        mb.showwarning("Get Cell", "No .SUBCKT found in SOURCE file.")
        return
    open_list_picker("Select Cell from Source (%d cells)" % len(cells), cells, on_pick or (lambda c: var_src_pri.set(c)))

def _set_status(lbl, kind, text):
    status_label(lbl, kind, text)

def check_embed_statuses(*args):
    lp = resolve_path(var_layout_path.get())
    if lp and os.path.isfile(lp):
        _set_status(lbl_layout_status, "ok" if lp.lower().endswith(('.gds', '.gds.gz', '.oas')) else "warn", "OK" if lp.lower().endswith(('.gds', '.gds.gz', '.oas')) else "Warn")
    elif lp:
        _set_status(lbl_layout_status, "err", "Dir" if os.path.isdir(lp) else "Err")
    else:
        _set_status(lbl_layout_status, "none", "")
    sp_path = resolve_path(var_src_path.get())
    if sp_path and os.path.isfile(sp_path):
        is_net = sp_path.lower().endswith(NETLIST_EXTS) or sp_path.lower().endswith(('.cdl.gz', '.sp.gz'))
        _set_status(lbl_src_status, "ok" if is_net else "warn", "OK" if is_net else "Warn")
    elif sp_path:
        _set_status(lbl_src_status, "err", "Dir" if os.path.isdir(sp_path) else "Err")
    else:
        _set_status(lbl_src_status, "none", "")
    sp_pri = var_src_pri.get().strip()
    if sp_path and os.path.isfile(sp_path) and sp_pri:
        if cdl_has_subckt(sp_path, sp_pri):
            _set_status(lbl_src_pri_status, "ok", "OK")
        else:
            _set_status(lbl_src_pri_status, "err", "Err")
    elif sp_pri:
        _set_status(lbl_src_pri_status, "err", "Err")
    else:
        _set_status(lbl_src_pri_status, "none", "")
    for var, lbl, expect in ((var_pwr_tcl, lbl_pwr_tcl_status, "power_trace.tcl"),
                             (var_pwr_tcl_drc, lbl_pwr_tcl_drc_status, "power.tcl")):
        pt = resolve_path(var.get())
        if pt and os.path.isfile(pt):
            good = os.path.basename(pt).lower() == expect
            _set_status(lbl, "ok" if good else "warn", "OK" if good else "Warn")
        elif pt:
            _set_status(lbl, "err", "Dir" if os.path.isdir(pt) else "Err")
        else:
            _set_status(lbl, "none", "")
    update_top_rd_status()

def validate_embed_params():
    issues = []
    if not var_pwr_name.get().strip():
        issues.append("- POWERNAME is empty")
    if not var_gnd_name.get().strip():
        issues.append("- GROUND NAME is empty")
    if not var_layout_pri.get().strip():
        issues.append("- LAYOUT PRIMARY is empty")
    if not var_src_pri.get().strip():
        issues.append("- SOURCE PRIMARY is empty")
    lp = resolve_path(var_layout_path.get())
    if not lp or not os.path.isfile(lp):
        issues.append("- LAYOUT PATH is invalid or non-existent")
    sp_path = resolve_path(var_src_path.get())
    if not sp_path or not os.path.isfile(sp_path):
        issues.append("- SOURCE PATH is invalid or non-existent")
    elif var_src_pri.get().strip() and not cdl_has_subckt(sp_path, var_src_pri.get().strip()):
        issues.append("- SOURCE PRIMARY not found in SOURCE file")
    pt = resolve_path(var_pwr_tcl.get())
    if not pt or not os.path.isfile(pt):
        issues.append("- power_trace.tcl is invalid or non-existent")
    pt_drc = resolve_path(var_pwr_tcl_drc.get())
    if not pt_drc or not os.path.isfile(pt_drc):
        issues.append("- power.tcl is invalid or non-existent")
    return issues

def check_rule_permissions():
    curr_user = get_current_username()
    if dir_mode_var.get() == "rule":
        p = project_var.get().strip()
        b = block_var.get().strip()
        if not p or not b:
            mb.showwarning("Action Blocked", "Project or Block field cannot be empty!")
            return False
        proj_path = home_path(p, "HARD_MACROS")
        if not os.path.isdir(proj_path):
            mb.showwarning("Action Blocked", "Project path does not exist!\nPlease check path:\n" + proj_path)
            return False
        block_path = os.path.join(proj_path, b)
        if os.path.exists(block_path):
            owner = path_owner_or_unknown(block_path)
            if owner != "unknown" and curr_user != "unknown" and owner != curr_user:
                mb.showwarning("Action Blocked", "Permission Denied!\nThis Block directory belongs to user " + owner + ".")
                return False
    else:
        d = de_var.get().strip()
        if not d or not os.path.isdir(d):
            mb.showwarning("Action Blocked", "Dir path is invalid or non-existent!")
            return False
        owner = path_owner_or_unknown(d)
        if owner != "unknown" and curr_user != "unknown" and owner != curr_user:
            mb.showwarning("Action Blocked", "Permission Denied!\nThis Dir directory belongs to user " + owner + ".")
            return False
    return True

# ---------------------------------------------------------------------------
# Design file discovery (netlists, TCL, GDS). One scoring model is used by
# every auto-fill path so the tool picks the same file everywhere.
# ---------------------------------------------------------------------------
def _is_netlist_name(fname):
    fl = fname.lower()
    return fl.endswith(NETLIST_EXTS) or fl.endswith(('.cdl.gz', '.sp.gz'))

def collect_files(roots, accept, max_depth=3, limit=5000):
    """Walk roots (shallow, garbage dirs skipped) and return matching files."""
    found = []
    seen = set()
    for root_dir in roots:
        if not root_dir or not os.path.isdir(root_dir):
            continue
        base_depth = root_dir.rstrip('/').count('/')
        for root, dirs, files in os.walk(root_dir):
            depth = root.rstrip('/').count('/') - base_depth
            if depth >= max_depth:
                dirs[:] = []
            dirs[:] = [d for d in dirs if not d.startswith('.') and d.lower() not in GARBAGE_DIRS]
            for f in files:
                if f.startswith('.') or not accept(f):
                    continue
                fp = os.path.join(root, f)
                if fp in seen:
                    continue
                seen.add(fp)
                found.append(fp)
                if len(found) >= limit:
                    return found
    return found

def score_netlist(full_p, block, now_ts=None):
    """Heuristic score for how likely a netlist is the LVS source of block."""
    if now_ts is None:
        now_ts = time.time()
    try:
        mt = os.path.getmtime(full_p)
    except Exception:
        mt = 0
    fname = os.path.basename(full_p).lower()
    base_name = fname
    for ext in ('.gz',) + NETLIST_EXTS:
        if base_name.endswith(ext):
            base_name = base_name[:-len(ext)]
    base_clean = re.sub(r'[^a-z0-9]', '', base_name)
    tokens = [t for t in re.split(r'[_\.\-]', base_name) if t]
    parent_dir = os.path.dirname(full_p).lower()
    parent_parts = [x for x in parent_dir.split('/') if x]
    score = 0
    ext = os.path.splitext(fname.replace('.gz', ''))[1]
    if ext == '.cdl':
        score += 40
    elif ext in ('.sp', '.spi', '.spice'):
        score += 10
    b_lower = (block or "").strip().lower()
    b_clean = re.sub(r'[^a-z0-9]', '', b_lower)
    if b_clean:
        if base_name == b_lower or base_clean == b_clean:
            score += 250
        elif base_name.startswith(b_lower + "_") or base_name.startswith(b_lower + "."):
            score += 180
        elif base_name.startswith(b_lower):
            score += 140
        if b_lower in tokens:
            score += 120
        elif b_clean and b_clean in base_clean:
            score += 70
        if b_lower in parent_parts:
            score += 60
        elif b_lower in parent_dir:
            score += 25
    for kw in ("top", "final", "release", "golden", "signoff", "lvs"):
        if kw in tokens:
            score += 35
        elif kw in base_name:
            score += 15
    ver_matches = re.findall(r'(?:^|[_\.\-])[rv](\d+)', base_name)
    if ver_matches:
        try:
            score += min(int(ver_matches[-1]) * 5, 30)
        except Exception:
            pass
    for bad in ("bak", "backup", "old", "trash", "test", "tmp", "dummy", "bad", "fail", "junk", "corrupt", "copy"):
        if bad in tokens:
            score -= 80
        elif bad in base_name:
            score -= 30
    if "_pre" in base_name or "_wip" in base_name or "_draft" in base_name:
        score -= 25
    for good_dir in ("release", "netlist", "cdl", "lvs", "final"):
        if good_dir in parent_parts:
            score += 20
            break
    for sim in SIM_DIR_HINTS:
        if sim in parent_parts or sim in tokens:
            score -= 90
            break
    age_days = (now_ts - mt) / 86400.0 if now_ts >= mt else 0
    if age_days <= 14:
        score += 20
    elif age_days <= 60:
        score += 10
    return score, mt

def rank_netlists(paths, block, verify_subckt=True, verify_top=8, max_verify_bytes=300 * 1024 * 1024):
    """Return [(score, mtime, path), ...] best first. When a block name is
    given, the best few candidates are opened and checked for .SUBCKT block."""
    now_ts = time.time()
    ranked = []
    for p in paths:
        s, mt = score_netlist(p, block, now_ts)
        ranked.append([s, mt, p])
    ranked.sort(key=lambda x: (-x[0], -x[1]))
    if verify_subckt and block:
        for item in ranked[:verify_top]:
            p = item[2]
            try:
                if p.lower().endswith('.gz') or os.path.getsize(p) > max_verify_bytes:
                    continue
            except Exception:
                continue
            if quick_has_subckt(p, block):
                item[0] += 300
            else:
                item[0] -= 40
        ranked.sort(key=lambda x: (-x[0], -x[1]))
    return [tuple(x) for x in ranked]

def _shared_root(path):
    parts = [x for x in path.replace('\\', '/').rstrip('/').split('/') if x]
    return bool(parts) and parts[-1] in ("FROM_DESIGN", "HARD_MACROS")

def find_newest_sp_file(base_path, block=None):
    """Best netlist near base_path (same dir, sub dirs, parent + siblings)."""
    if not base_path or not os.path.exists(base_path):
        return ""
    base_dir = base_path if os.path.isdir(base_path) else os.path.dirname(base_path)
    if not os.path.isdir(base_dir):
        return ""
    if block is None:
        block = ui_val("block_var").strip()
    roots = [base_dir]
    depth = 1 if _shared_root(base_dir) else 3
    files = collect_files([base_dir], _is_netlist_name, max_depth=depth)
    if not _shared_root(base_dir):
        parent_dir = os.path.dirname(base_dir.rstrip('/'))
        if parent_dir and parent_dir != base_dir and not _shared_root(parent_dir) and parent_dir.rstrip('/') != HOME_ROOT.rstrip('/'):
            for f in collect_files([parent_dir], _is_netlist_name, max_depth=2):
                if f not in files:
                    files.append(f)
    if not files:
        return ""
    ranked = rank_netlists(files, block)
    return ranked[0][2] if ranked else ""

def find_newest_tf_file(directory_path):
    resolved = resolve_path(directory_path)
    if not resolved or not os.path.exists(resolved):
        return ""
    base_dir = resolved if os.path.isdir(resolved) else os.path.dirname(resolved)
    best_file = ""
    best_time = -1
    for f in list_dir_safe(base_dir):
        if f.startswith('.') or not f.lower().endswith('.tf'):
            continue
        full_p = os.path.join(base_dir, f)
        try:
            mt = os.path.getmtime(full_p)
        except Exception:
            continue
        if os.path.isfile(full_p) and mt > best_time:
            best_time = mt
            best_file = full_p
    return best_file

def select_newest_tf_action():
    curr = var_laker_tf.get().strip()
    if not curr:
        curr = os.path.join(TF_ROOT, var_f.get(), var_p.get() + "_" + var_c.get()) + "/"
    resolved = resolve_path(curr)
    target_dir = resolved if os.path.isdir(resolved) else os.path.dirname(resolved)
    newest = find_newest_tf_file(target_dir)
    if newest:
        var_laker_tf.set(newest)
        log("> Auto-selected newest TF: " + os.path.basename(newest))
    else:
        log("> Warning: No .tf file found under " + target_dir)

def get_extended_search_dirs(base_path=None):
    search_dirs = []
    def add_dir(d, max_sub_depth=1):
        if not d or not os.path.isdir(d):
            return
        d_norm = os.path.abspath(d).replace('\\', '/')
        if d_norm not in search_dirs:
            search_dirs.append(d_norm)
        if max_sub_depth <= 0:
            return
        for item in sorted(list_dir_safe(d_norm)):
            if item.startswith('.') or item.lower() in GARBAGE_DIRS:
                continue
            sub = os.path.join(d_norm, item).replace('\\', '/')
            if os.path.isdir(sub):
                if sub not in search_dirs:
                    search_dirs.append(sub)
                if max_sub_depth > 1:
                    for s2 in sorted(list_dir_safe(sub)):
                        if s2.startswith('.') or s2.lower() in GARBAGE_DIRS:
                            continue
                        sub2 = os.path.join(sub, s2).replace('\\', '/')
                        if os.path.isdir(sub2) and sub2 not in search_dirs:
                            search_dirs.append(sub2)
    home_norm = HOME_ROOT.rstrip('/')
    resolved = resolve_path(base_path) if base_path else ""
    if resolved and os.path.exists(resolved):
        base_dir = resolved if os.path.isdir(resolved) else os.path.dirname(resolved)
        add_dir(base_dir, max_sub_depth=0 if _shared_root(base_dir) else 2)
        p1 = os.path.dirname(base_dir.rstrip('/'))
        if p1 and os.path.isdir(p1) and p1 != base_dir and p1.rstrip('/') != home_norm and p1 != '/' and not _shared_root(p1):
            add_dir(p1, max_sub_depth=2)
            p2 = os.path.dirname(p1)
            if p2 and os.path.isdir(p2) and p2 != p1 and p2.rstrip('/') != home_norm and p2 != '/' and not _shared_root(p2):
                add_dir(p2, max_sub_depth=1)
    p = ui_val("project_var").strip()
    b = ui_val("block_var").strip()
    if p:
        rd = ui_val("rd_name_var").strip()
        if rd and rd.upper() != "ALL":
            add_dir(home_path(p, "FROM_DESIGN", rd), max_sub_depth=2)
        else:
            add_dir(home_path(p, "FROM_DESIGN"), max_sub_depth=2)
        if b:
            add_dir(home_path(p, "HARD_MACROS", b), max_sub_depth=1)
    de = resolve_path(ui_val("de_var"))
    if de and os.path.isdir(de):
        add_dir(de, max_sub_depth=1)
    return search_dirs

def _tcl_kind_match(fname, kind, blk_l):
    fl = fname.lower()
    if not (fl.endswith('.tcl') or fl.endswith('.t')):
        return 0
    if kind == "trace":
        if fl == "power_trace.tcl":
            return 100
        if "power_trace" in fl or "pwr_trace" in fl:
            return 60
        if blk_l and blk_l in fl and "trace" in fl:
            return 40
        return 0
    if fl == "power.tcl":
        return 100
    if "trace" in fl:
        return 0
    if fl.startswith("power") or fl.startswith("pwr"):
        return 50
    if blk_l and blk_l in fl and "power" in fl:
        return 40
    return 0

def find_tcl_near(ref_path, kind):
    """kind: 'trace' -> power_trace.tcl, 'power' -> power.tcl.
    Closer directories win; within a directory the exact name wins."""
    blk_l = ui_val("block_var").strip().lower()
    best = ("", -1)
    for order, s_dir in enumerate(get_extended_search_dirs(ref_path)):
        for f in list_dir_safe(s_dir):
            if f.startswith('.'):
                continue
            m = _tcl_kind_match(f, kind, blk_l)
            if not m:
                continue
            fp = os.path.join(s_dir, f)
            if not os.path.isfile(fp):
                continue
            score = m * 10 - order
            if score > best[1]:
                best = (fp, score)
        if best[1] >= 1000 - order:
            break
    return best[0]

def auto_find_tcl_from_cdl(cdl_path, force=False):
    curr_pt = resolve_path(var_pwr_tcl.get())
    if force or not curr_pt or not os.path.isfile(curr_pt):
        found_pt = find_tcl_near(cdl_path, "trace")
        if found_pt and auto_set(var_pwr_tcl, found_pt, "pwr_tcl", force=force):
            log("> Auto found power_trace.tcl: " + found_pt)
    curr_pd = resolve_path(var_pwr_tcl_drc.get())
    if force or not curr_pd or not os.path.isfile(curr_pd):
        found_pd = find_tcl_near(cdl_path, "power")
        if found_pd and auto_set(var_pwr_tcl_drc, found_pd, "pwr_tcl_drc", force=force):
            log("> Auto found power.tcl: " + found_pd)

def auto_fetch_newest_sp():
    target_sp = ""
    for ref in (var_pwr_tcl.get(), var_pwr_tcl_drc.get(), var_src_path.get(), de_var.get()):
        rp = resolve_path(ref)
        if rp and os.path.exists(rp):
            target_sp = find_newest_sp_file(rp)
            if target_sp:
                break
    if target_sp:
        auto_set(var_src_path, target_sp, "src_path", force=True)
        auto_find_tcl_from_cdl(target_sp)
        fill_top_cell(force=True)
        log("> Auto fetched best SP/CDL: " + target_sp)
    else:
        log("> Warning: No SP/CDL file found in target search locations.")

def popup_select_rd_ui(rd_options, on_select_callback):
    picked = [False]
    def on_pick(chosen):
        picked[0] = True
        rd_name_var.set(chosen)
        on_select_callback(chosen)
    def on_destroy(e):
        if e.widget is top and not picked[0]:
            reset_smart_button_ui_state()
    top = open_list_picker("Select RD_NAME", rd_options, on_pick, geometry="320x380")
    top.bind('<Destroy>', on_destroy, add='+')

def _find_tcl_pair_around(sp_dir, stop_dir):
    found_pt, found_pd = "", ""
    search_dirs = []
    if sp_dir and os.path.isdir(sp_dir):
        search_dirs.append(sp_dir)
        for d in sorted(list_dir_safe(sp_dir)):
            sd = os.path.join(sp_dir, d)
            if not d.startswith('.') and os.path.isdir(sd):
                search_dirs.append(sd)
        parent_d = os.path.dirname(sp_dir.rstrip('/'))
        if parent_d and os.path.isdir(parent_d) and parent_d.rstrip('/') != stop_dir.rstrip('/'):
            search_dirs.append(parent_d)
            for d in sorted(list_dir_safe(parent_d)):
                sd = os.path.join(parent_d, d)
                if not d.startswith('.') and os.path.isdir(sd) and sd not in search_dirs:
                    search_dirs.append(sd)
    for s_dir in search_dirs:
        if not found_pt and os.path.isfile(os.path.join(s_dir, "power_trace.tcl")):
            found_pt = os.path.join(s_dir, "power_trace.tcl")
        if not found_pd and os.path.isfile(os.path.join(s_dir, "power.tcl")):
            found_pd = os.path.join(s_dir, "power.tcl")
    return found_pt, found_pd

def smart_find_from_design_cdl_and_tcl():
    btn_top_smart.config(state="disabled", text="Searching...")
    p = project_var.get().strip()
    b = block_var.get().strip()
    if not p:
        parts = [x for x in de_var.get().strip().replace('\\', '/').split('/') if x]
        home_parts = [x for x in HOME_ROOT.split('/') if x]
        n = len(home_parts)
        if len(parts) >= n + 1 and parts[:n] == home_parts:
            p = parts[n]
            project_var.set(p)
        if len(parts) >= n + 3 and parts[n + 1] == 'HARD_MACROS':
            b = parts[n + 2]
            block_var.set(b)
    from_design_dir = home_path(p, "FROM_DESIGN") if p else ""
    if not from_design_dir or not os.path.isdir(from_design_dir):
        log("> Warning: FROM_DESIGN directory not found: " + safe_unicode(from_design_dir))
        reset_smart_button_ui_state()
        return
    available_rds = [r for r in get_subdirs(from_design_dir) if r]

    def background_search_task(selected_rd):
        effective_rd = selected_rd if (selected_rd and selected_rd.upper() != "ALL") else ""
        search_root = os.path.join(from_design_dir, effective_rd) if effective_rd else from_design_dir
        if not os.path.isdir(search_root):
            search_root = from_design_dir
        # Search deep enough to always find something, even for RD=ALL.
        depth = 5 if effective_rd else 4
        candidates = collect_files([search_root], _is_netlist_name, max_depth=depth, limit=8000)
        ranked = rank_netlists(candidates, b)
        best_cdl = ranked[0][2] if ranked else ""
        top3 = ranked[:3]
        sp_dir = os.path.dirname(best_cdl) if best_cdl else search_root
        found_pt, found_pd = _find_tcl_pair_around(sp_dir, from_design_dir)
        run_on_main(apply_search_results, search_root, effective_rd, best_cdl, top3, found_pt, found_pd)

    def apply_search_results(search_root, effective_rd, best_cdl, top3, found_pt, found_pd):
        snapshot_state()
        btn_update_undo.config(text="Undo", fg="#C0392B")
        recolor_button_icon(btn_update_undo)
        log("> Smart Searching in: " + search_root)
        for rank_i, item in enumerate(top3):
            log("    #%d score=%-5d %s" % (rank_i + 1, item[0], item[2]))
        if best_cdl:
            auto_set(var_src_path, best_cdl, "src_path", force=True)
            log("> Found CDL/SP: " + best_cdl)
            if not effective_rd:
                rd = extract_rd_from_source_path(best_cdl)
                if rd:
                    rd_name_var.set(rd)
        else:
            log("> Warning: No CDL/SP file found under " + search_root)
        if found_pt:
            auto_set(var_pwr_tcl, found_pt, "pwr_tcl", force=True)
            log("> Found power_trace.tcl: " + found_pt)
        elif best_cdl:
            auto_find_tcl_from_cdl(best_cdl, force=True)
        if found_pd:
            auto_set(var_pwr_tcl_drc, found_pd, "pwr_tcl_drc", force=True)
            log("> Found power.tcl: " + found_pd)
        parse_and_fill_power_tcl(quiet=True)
        fill_top_cell(force=True)
        update_layout_gds_candidates(force=True)
        parse_dir_for_fp(force=True)
        check_embed_statuses()
        reset_smart_button_ui_state()

    def execute_search_with_rd(selected_rd):
        btn_top_smart.config(state="disabled", text="Searching...")
        busy_begin("smart_btn", "Smart search", (lbl_src_status, lbl_pwr_tcl_status, lbl_pwr_tcl_drc_status))
        def _runner():
            try:
                background_search_task(selected_rd)
            except Exception as e:
                log("> Smart search error: " + safe_unicode(e))
                run_on_main(reset_smart_button_ui_state)
        start_daemon_thread(_runner)

    if len(available_rds) == 1:
        # Only one RD folder: no need to ask.
        execute_search_with_rd(available_rds[0])
    elif available_rds:
        popup_select_rd_ui(["ALL"] + available_rds, execute_search_with_rd)
    else:
        execute_search_with_rd(rd_name_var.get().strip())

def reset_smart_button_ui_state():
    busy_end("smart_btn")
    is_proj_valid = is_project_name(project_var.get().strip())
    if is_proj_valid:
        btn_top_smart.config(state="normal", text="Smart", bg="#27AE60", fg="#FFFFFF")
    else:
        btn_top_smart.config(state="disabled", text="Smart", bg="#D5D8DC", fg="#7F8C8D")
    recolor_button_icon(btn_top_smart)

def on_smart_button_trigger():
    smart_find_from_design_cdl_and_tcl()

def update_smart_buttons_visibility_and_state(*args):
    is_proj_valid = is_project_name(project_var.get().strip())
    is_rule = (dir_mode_var.get() == "rule")
    if is_rule and mode_var.get() in ("auto", "text"):
        if not btn_top_smart.winfo_ismapped():
            btn_top_smart.pack(side='right', padx=2)
    else:
        btn_top_smart.pack_forget()
    if btn_top_smart.cget("text") != "Smart":
        return
    if is_proj_valid:
        btn_top_smart.config(state="normal", bg="#27AE60", fg="#FFFFFF")
    else:
        btn_top_smart.config(state="disabled", bg="#D5D8DC", fg="#7F8C8D")
    recolor_button_icon(btn_top_smart)

def on_src_path_change(*args):
    if is_auto_filling():
        check_embed_statuses()
        return
    path = resolve_path(var_src_path.get().strip())
    if smart_var.get() == 1 and path:
        if os.path.isfile(path) and not _is_netlist_name(path):
            best = find_newest_sp_file(os.path.dirname(path))
            if best:
                auto_set(var_src_path, best, "src_path", force=True)
                log("> Auto-corrected CDL/SP path: " + best)
        elif os.path.isdir(path):
            best = find_newest_sp_file(path)
            if best:
                auto_set(var_src_path, best, "src_path", force=True)
                log("> Picked CDL/SP in folder: " + best)
    path_now = resolve_path(var_src_path.get())
    if path_now and os.path.isfile(path_now):
        auto_find_tcl_from_cdl(path_now)
        fill_top_cell(force=False)
    check_embed_statuses()

def extract_tcl_tokens(target_var, text):
    """Tokens assigned to target_var. Accepts all common spellings:
    set_global_variable X v | set global_variable X v | set [::]global_variable(X) v
    | set [::]X v ; values may be {..}, "..", [list ..] or bare words."""
    tv = re.escape(target_var)
    m = re.search(r'^\s*(?:set_global_variable\s+' + tv + r'|set\s+(?:::)?global_variable\s+' + tv +
                  r'|set\s+(?:::)?global_variable\(\s*' + tv + r'\s*\)|set\s+(?:::)?' + tv + r')\s+(.*)$',
                  text, re.IGNORECASE)
    if not m:
        return []
    val = m.group(1).strip()
    val = re.sub(r';\s*#.*$', '', val).strip()
    val = re.sub(r'^\[\s*list\b', '', val)
    tokens = val.replace('{', ' ').replace('}', ' ').replace('[', ' ').replace(']', ' ').replace('"', ' ').replace("'", ' ').split()
    return [t for t in tokens if t.lower() not in ('empty', 'list', '')]

_tcl_cache = {}

def read_tcl_lines_flattened(resolved_path):
    if not resolved_path or not os.path.isfile(resolved_path):
        return []
    sig = _file_sig(resolved_path)
    hit = _tcl_cache.get(resolved_path)
    if hit and hit[0] == sig:
        return hit[1]
    flattened = []
    buf = ""
    for line in read_text(resolved_path, use_cache=False).splitlines():
        line_s = line.strip()
        if line_s.endswith('\\'):
            buf += " " + line_s[:-1].strip()
        else:
            buf += " " + line_s
            flattened.append(buf.strip())
            buf = ""
    if buf:
        flattened.append(buf.strip())
    _tcl_cache[resolved_path] = (sig, flattened)
    return flattened

GND_KEYWORDS = ('vss', 'gnd', 'vee', 'avee', 'vssa', 'avss', 'lvdsvss', 'vssr', 'vgg', 'vgl', 'vbb', 'vneg')

def _looks_like_ground(name):
    nl = name.lower()
    for k in GND_KEYWORDS:
        if nl.startswith(k) or ('_' + k) in nl or nl.endswith(k):
            return True
    return nl in ('sub', 'psub', 'substrate')

def extract_pwr_nets_from_tcl_file(file_path):
    lines = read_tcl_lines_flattened(resolve_path(file_path))
    if not lines:
        return [], []
    pwr_list, gnd_list = [], []
    try:
        for line_s in lines:
            if not line_s or line_s.startswith('#'):
                continue
            m = re.search(r'lappend\s+POWER_TABLE\s*\{\s*["\']?([^}"\']+?)["\']?\s*([-+]?\d[\d\.]*)?\s*\}', line_s, re.IGNORECASE)
            if m:
                vol_val = None
                if m.group(2):
                    try:
                        vol_val = float(m.group(2))
                    except ValueError:
                        vol_val = None
                for tok in m.group(1).strip().split():
                    t_clean = tok.strip('[]{}"\'')
                    if not t_clean or t_clean.replace('.', '', 1).lstrip('+-').isdigit():
                        continue
                    if (vol_val is not None and vol_val <= 0) or (vol_val is None and _looks_like_ground(t_clean)):
                        if t_clean not in gnd_list:
                            gnd_list.append(t_clean)
                    elif t_clean not in pwr_list:
                        pwr_list.append(t_clean)
            for t in extract_tcl_tokens('PWR_NAMES', line_s):
                if t not in pwr_list:
                    pwr_list.append(t)
            for name in ('GND_NAMES', 'NEG_NAMES'):
                for t in extract_tcl_tokens(name, line_s):
                    if t not in gnd_list:
                        gnd_list.append(t)
    except Exception as e:
        log("> Extract power nets error: " + safe_unicode(e))
    return pwr_list, gnd_list

def parse_and_fill_power_tcl(quiet=False):
    mode = pwr_mode_var.get()
    if mode == "_t":
        target_path = resolve_path(var_pwr_tcl_drc.get())
    else:
        target_path = resolve_path(var_pwr_tcl.get())
    if not target_path or not os.path.isfile(target_path):
        # Fall back to the other TCL instead of silently doing nothing.
        alt = resolve_path(var_pwr_tcl_drc.get() if mode != "_t" else var_pwr_tcl.get())
        if alt and os.path.isfile(alt):
            target_path = alt
        else:
            if not quiet:
                mb.showwarning("Warning", "Selected mode TCL path is empty or invalid!")
                log("> Error: Target TCL file not found.")
            return
    pwr_list, gnd_list = extract_pwr_nets_from_tcl_file(target_path)
    pwr_str = " ".join(pwr_list)
    gnd_str = " ".join(gnd_list)
    if pwr_str:
        var_cold_pwr.set(pwr_str)
        var_pwr_name.set(pwr_str)
    if gnd_str:
        var_gnd_name.set(gnd_str)
    if pwr_str or gnd_str:
        log("> Power/Ground names from " + os.path.basename(target_path) + ": PWR=[" + pwr_str + "] GND=[" + gnd_str + "]")
    elif not quiet:
        log("> Warning: No PWR/GND names found in TCL file.")

def try_fill_sp_from_dir(target_dir, force=False):
    curr_sp = resolve_path(var_src_path.get())
    if force or not curr_sp or not os.path.isfile(curr_sp):
        best = find_newest_sp_file(target_dir)
        if best and auto_set(var_src_path, best, "src_path", force=force):
            log("> Auto-linked CDL/SP from TCL/Path: " + best)
            fill_top_cell(force=False)

def _auto_correct_tcl_path(var, target_filename, key):
    if smart_var.get() != 1:
        return
    path = resolve_path(var.get().strip())
    if os.path.isfile(path):
        return
    if os.path.isdir(path):
        pt = os.path.join(path, target_filename)
        if os.path.isfile(pt):
            auto_set(var, pt, key, force=True)
        else:
            kind = "trace" if "trace" in target_filename else "power"
            cand = find_tcl_near(path, kind)
            if cand:
                auto_set(var, cand, key, force=True)

_pwr_tcl_updating = False

def _on_tcl_change(var, other_var, target_filename, other_filename, key, other_key, mode_tag):
    global _pwr_tcl_updating
    if syncing_from_text or _pwr_tcl_updating or is_auto_filling():
        debounce("embed_status", 150, check_embed_statuses)
        return
    _pwr_tcl_updating = True
    try:
        _auto_correct_tcl_path(var, target_filename, key)
        p_now = resolve_path(var.get())
        if os.path.isfile(p_now):
            curr_other = resolve_path(other_var.get())
            if not curr_other or not os.path.isfile(curr_other):
                kind = "trace" if "trace" in other_filename else "power"
                cand = find_tcl_near(p_now, kind)
                if cand:
                    auto_set(other_var, cand, other_key)
            try_fill_sp_from_dir(os.path.dirname(p_now))
            if pwr_mode_var.get() == mode_tag:
                parse_and_fill_power_tcl(quiet=True)
    finally:
        _pwr_tcl_updating = False
        debounce("embed_status", 150, check_embed_statuses)

def on_pwr_trace_tcl_change(*args):
    _on_tcl_change(var_pwr_tcl, var_pwr_tcl_drc, "power_trace.tcl", "power.tcl", "pwr_tcl", "pwr_tcl_drc", ".t")

def on_pwr_tcl_drc_change(*args):
    _on_tcl_change(var_pwr_tcl_drc, var_pwr_tcl, "power.tcl", "power_trace.tcl", "pwr_tcl_drc", "pwr_tcl", "_t")

_smart_cycle_state = 0

def on_smart_pwr_click():
    global _smart_cycle_state
    _smart_cycle_state = (_smart_cycle_state + 1) % 3
    if _smart_cycle_state == 0:
        pwr_mode_var.set(".t")
        btn_pwr_smart.config(text="Pwr: power_trace.tcl")
        parse_and_fill_power_tcl(quiet=False)
    elif _smart_cycle_state == 1:
        pwr_mode_var.set("_t")
        btn_pwr_smart.config(text="Pwr: power.tcl")
        parse_and_fill_power_tcl(quiet=False)
    else:
        var_cold_pwr.set("?VDD? ?VCC?")
        var_pwr_name.set("?VDD? ?VCC?")
        var_gnd_name.set("?VGG? ?VSS? ?GND? VGL")
        pwr_mode_var.set(".t")
        btn_pwr_smart.config(text="Pwr: Default")
        log("> Reset Power/Ground names to default.")

POWER_CHECK_VARIABLES = ("PWR_NAMES", "NEG_NAMES", "GND_NAMES", "IO_PAD_NAMES")

POWER_CHECK_VARIABLE_ALIASES = {
    "PWR_NAMES": ("PWR_NAMES",),
    "NEG_NAMES": ("NEG_NAMES",),
    "GND_NAMES": ("GND_NAMES",),
    "IO_PAD_NAMES": ("IO_PAD_NAMES", "IOPAD_NAMES")
}

def _canonical_power_check_variable(var_name):
    name = var_name.strip().strip('{}"\'').upper()
    if "::" in name:
        name = name.split("::")[-1]
    for canonical in POWER_CHECK_VARIABLES:
        if name in POWER_CHECK_VARIABLE_ALIASES.get(canonical, (canonical,)):
            return canonical
    return ""

def _append_unique_ignore_case(items, value):
    value_lower = value.lower()
    for old_value in items:
        if old_value.lower() == value_lower:
            return
    items.append(value)

def _tcl_logical_commands(lines):
    commands = []
    command = ""
    square_depth = 0
    brace_depth = 0
    for raw_line in lines:
        line = raw_line.strip()
        if not command and (not line or line.startswith('#')):
            continue
        continued = line.endswith('\\')
        if continued:
            line = line[:-1].rstrip()
        command = (command + " " + line) if command else line
        square_depth += line.count('[') - line.count(']')
        brace_depth += line.count('{') - line.count('}')
        if continued or square_depth > 0 or brace_depth > 0:
            continue
        if command:
            commands.append(command.strip())
        command = ""
        square_depth = 0
        brace_depth = 0
    if command:
        commands.append(command.strip())
    return commands

def _tcl_list_tokens(value_text):
    cleaned = re.sub(r'[\[\]{}"\']', ' ', value_text)
    tokens = []
    seen = set()
    for token in cleaned.split():
        token = token.strip().strip(',;')
        token_lower = token.lower()
        if token.startswith('#'):
            break
        if not token or token_lower in ("list", "concat", "empty") or token.startswith('$'):
            continue
        if token_lower not in seen:
            seen.add(token_lower)
            tokens.append(token)
    return tokens

_TCL_SET_PATTERNS = (
    re.compile(r'^set(?:_global_variable|\s+global_variable)\s+(\S+)\s+(.+)$', re.IGNORECASE),
    re.compile(r'^set\s+(?:::)?global_variable\(([^)]+)\)\s+(.+)$', re.IGNORECASE),
    re.compile(r'^set\s+((?:::)?(?:[A-Za-z0-9_]+::)*[A-Za-z0-9_]+)\s+(.+)$', re.IGNORECASE),
    re.compile(r'^lappend\s+((?:::)?(?:[A-Za-z0-9_]+::)*[A-Za-z0-9_]+)\s+(.+)$', re.IGNORECASE),
)

def extract_power_check_groups_from_tcl_file(file_path):
    groups = {}
    seen_groups = {}
    for variable_name in POWER_CHECK_VARIABLES:
        groups[variable_name] = []
        seen_groups[variable_name] = set()
    lines = read_tcl_lines_flattened(resolve_path(file_path))
    if not lines:
        return groups
    try:
        for command in _tcl_logical_commands(lines):
            match = None
            for pat in _TCL_SET_PATTERNS:
                match = pat.match(command)
                if match:
                    break
            if not match:
                continue
            canonical = _canonical_power_check_variable(match.group(1))
            if not canonical:
                continue
            for net_name in _tcl_list_tokens(match.group(2)):
                nl = net_name.lower()
                if nl not in seen_groups[canonical]:
                    seen_groups[canonical].add(nl)
                    groups[canonical].append(net_name)
    except Exception as error:
        log("> Extract power check groups error: " + safe_unicode(error))
    return groups

def _flatten_power_check_groups(groups):
    nets = []
    seen = set()
    for variable_name in POWER_CHECK_VARIABLES:
        for net_name in groups.get(variable_name, []):
            nl = net_name.lower()
            if nl not in seen:
                seen.add(nl)
                nets.append(net_name)
    return sorted(nets, key=lambda item: item.lower())

def _lower_name_set(items):
    return set([item.lower() for item in items])

def _power_check_natural_sort_key(value):
    key_parts = []
    for part in re.split(r'(\d+)', value.lower()):
        if part.isdigit():
            key_parts.append((0, int(part)))
        else:
            key_parts.append((1, part))
    return key_parts

def _read_power_check_cdl_cell_block(file_path, cell_name):
    lines = read_cdl_lines_flattened(resolve_path(file_path))
    if not lines or not cell_name:
        return ""
    block_lines = []
    in_subckt = False
    for line_s in lines:
        line_lower = line_s.lower()
        if line_lower.startswith('.subckt'):
            parts = line_s.split()
            found_name = parts[1].strip('[]{}"\'') if len(parts) > 1 else ""
            in_subckt = found_name.lower() == cell_name.lower()
            if in_subckt:
                block_lines.append(line_s + "\n")
            continue
        if in_subckt:
            if not line_s.startswith('*'):
                block_lines.append(line_s + "\n")
            if line_lower.startswith('.ends'):
                break
    return re.sub(r'\\([<>\[\]])', r'\1', ''.join(block_lines))

def _compile_power_check_index_pattern(wildcard_name):
    wildcard_match = re.search(r'[<\[]\?+[>\]]', wildcard_name)
    if not wildcard_match:
        return None
    open_c = wildcard_name[wildcard_match.start()]
    close_c = '>' if open_c == '<' else ']'
    fixed_before = wildcard_name[:wildcard_match.start()]
    fixed_after = wildcard_name[wildcard_match.end():]
    expression = re.escape(fixed_before) + re.escape(open_c) + r'([0-9]+)' + re.escape(close_c) + re.escape(fixed_after)
    return re.compile(r'(?<![A-Za-z0-9_.])' + expression + r'(?![A-Za-z0-9.])', re.IGNORECASE)

def _find_power_check_index_matches(file_path, cell_name, tcl_names):
    matches_by_name = {}
    block_text = _read_power_check_cdl_cell_block(file_path, cell_name)
    for wildcard_name in tcl_names:
        index_pattern = _compile_power_check_index_pattern(wildcard_name)
        if index_pattern is None:
            continue
        matches = []
        seen = set()
        if block_text:
            for match in index_pattern.finditer(block_text):
                ml = match.group(0).lower()
                if ml not in seen:
                    seen.add(ml)
                    matches.append(match.group(0))
        matches_by_name[wildcard_name] = sorted(matches, key=_power_check_natural_sort_key)
    return matches_by_name

def _expand_power_check_index_names(tcl_names, matches_by_name):
    expanded_names = []
    seen = set()
    for tcl_name in tcl_names:
        for name in (matches_by_name.get(tcl_name, []) or [tcl_name]):
            if name.lower() not in seen:
                seen.add(name.lower())
                expanded_names.append(name)
    return sorted(expanded_names, key=_power_check_natural_sort_key)

def open_power_check_window():
    top = tk.Toplevel(w)
    top.title("Power Check Comparison Tools")
    top.geometry("1000x680")
    top.bind("<Escape>", lambda e: top.destroy())
    category_var = tk.StringVar(value="ALL")
    sync_scroll_var = tk.BooleanVar(value=True)
    show_col1_var = tk.BooleanVar(value=True)
    show_col2_var = tk.BooleanVar(value=True)
    show_col3_var = tk.BooleanVar(value=True)
    io_pad_fold_state = {}
    diff_summary_data = {"pt_extra": [], "pt_missing": [], "pd_extra": [], "pd_missing": []}
    f_top_ctrl = tk.Frame(top)
    f_top_ctrl.pack(fill='x', padx=8, pady=(8, 2))
    tk.Label(f_top_ctrl, text="CDL Cell:", font=("Helvetica", 10, "bold"), image=get_icon("chip", "#2C3E50") or "", compound='left').pack(side='left', padx=(0, 4))
    chk_cell_var = tk.StringVar(value=var_src_pri.get().strip())
    entry_chk_cell = tk.Entry(f_top_ctrl, textvariable=chk_cell_var, width=18)
    entry_chk_cell.pack(side='left', padx=2)
    attach_entry_history(entry_chk_cell, chk_cell_var, "chk_cell")
    ToolTip(entry_chk_cell, "輸入欲比對的 CDL Subcircuit 單元名稱 (支援歷史紀錄)")
    btn_chk_get_cell = tk.Button(f_top_ctrl, text="Get Cell", command=lambda: open_cell_picker(lambda c: chk_cell_var.set(c)))
    btn_chk_get_cell.pack(side='left', padx=2)
    ToolTip(btn_chk_get_cell, "從 CDL 搜尋並選擇電路單元")
    def set_top():
        top_name = get_top_subckt(resolve_path(var_src_path.get()), prefer_name=block_var.get().strip())
        if top_name:
            chk_cell_var.set(top_name)
    btn_chk_top = tk.Button(f_top_ctrl, text="Auto", command=set_top)
    btn_chk_top.pack(side='left', padx=2)
    ToolTip(btn_chk_top, "使用最上層 (或與 Block 同名) 的單元名稱")
    tk.Label(f_top_ctrl, text="Filter Nets:", font=("Helvetica", 10, "bold"), image=get_icon("search", "#2C3E50") or "", compound='left').pack(side='left', padx=(12, 4))
    filter_var = tk.StringVar()
    entry_filter = tk.Entry(f_top_ctrl, textvariable=filter_var, width=15)
    entry_filter.pack(side='left', padx=2)
    attach_entry_history(entry_filter, filter_var, "filter")
    ToolTip(entry_filter, "輸入網路關鍵字進行即時過濾 (支援歷史紀錄)")
    btn_chk_filter_clear = tk.Button(f_top_ctrl, text="✕", command=lambda: filter_var.set(""), width=2, fg="#7F8C8D")
    btn_chk_filter_clear.pack(side='left')
    ToolTip(btn_chk_filter_clear, "清除過濾條件")
    f_category = tk.Frame(top)
    f_category.pack(fill='x', padx=8, pady=2)
    tk.Label(f_category, text="Category:", font=("Helvetica", 9, "bold")).pack(side='left', padx=(0, 4))
    for category_name in ("ALL",) + POWER_CHECK_VARIABLES:
        tk.Radiobutton(f_category, text=category_name, variable=category_var, value=category_name, indicatoron=0, selectcolor="#B9D8EE", padx=5, pady=1).pack(side='left', padx=1)
    f_opts_bar = tk.Frame(top)
    f_opts_bar.pack(fill='x', padx=8, pady=2)
    tk.Checkbutton(f_opts_bar, text="Synchronized Scroll", variable=sync_scroll_var, font=("Helvetica", 9)).pack(side='left', padx=2)
    tk.Label(f_opts_bar, text="Show Panels:", font=("Helvetica", 9, "bold")).pack(side='left', padx=(10, 2))
    def auto_equalize_columns(event=None):
        try:
            top.update_idletasks()
            panes = paned_win.panes()
            n = len(panes)
            if n <= 1:
                return
            tot_w = paned_win.winfo_width()
            if tot_w <= 50:
                tot_w = top.winfo_width() - 20
            if tot_w <= 50:
                tot_w = 980
            col_w = float(tot_w) / float(n)
            for idx in range(n - 1):
                paned_win.sash_place(idx, int((idx + 1) * col_w), 0)
        except Exception:
            pass
    def update_panes_visibility():
        current_panes = [str(x) for x in paned_win.panes()]
        for show_var, frame in ((show_col1_var, lf1), (show_col2_var, lf2), (show_col3_var, lf3)):
            if show_var.get():
                if str(frame) not in current_panes:
                    paned_win.add(frame)
            elif str(frame) in current_panes:
                paned_win.forget(frame)
        auto_equalize_columns()
    tk.Checkbutton(f_opts_bar, text="CDL", variable=show_col1_var, command=update_panes_visibility).pack(side='left', padx=2)
    tk.Checkbutton(f_opts_bar, text="power_trace", variable=show_col2_var, command=update_panes_visibility).pack(side='left', padx=2)
    def toggle_power_tcl_panel():
        if show_col3_var.get():
            category_var.set("ALL")
        update_panes_visibility()
    tk.Checkbutton(f_opts_bar, text="power.tcl", variable=show_col3_var, command=toggle_power_tcl_panel).pack(side='left', padx=2)
    btn_eq = tk.Button(f_opts_bar, text="Equalize (1:1:1)", command=auto_equalize_columns, font=("Helvetica", 8, "bold"), bg="#2980B9", fg="#FFFFFF", padx=6, pady=0)
    btn_eq.pack(side='right', padx=4)
    ToolTip(btn_eq, "重設三欄寬度為 1:1:1 平均分配")
    f_stat_bar = tk.Frame(top, bg="#EAEDED", bd=1, relief="solid")
    f_stat_bar.pack(fill='x', padx=8, pady=3, ipady=3)
    for col_i in range(3):
        f_stat_bar.columnconfigure(col_i, weight=1)
    lbl_stat_cdl = tk.Label(f_stat_bar, text="CDL: 0 nets", font=("Helvetica", 9, "bold"), bg="#EAEDED", fg="#2C3E50")
    lbl_stat_cdl.grid(row=0, column=0, sticky='nsew')
    lbl_stat_pt = tk.Label(f_stat_bar, text="power_trace: 0 extra, 0 missing", font=("Helvetica", 9, "bold"), bg="#EAEDED", fg="#16A085", compound='left')
    lbl_stat_pt.grid(row=0, column=1, sticky='nsew')
    ToolTip(lbl_stat_pt, "power_trace.tcl 統計：\n綠色 extra 為多定義網路，紅色 missing 為遺漏網路")
    lbl_stat_pd = tk.Label(f_stat_bar, text="power.tcl: 0 extra, 0 missing", font=("Helvetica", 9, "bold"), bg="#EAEDED", fg="#8E44AD", compound='left')
    lbl_stat_pd.grid(row=0, column=2, sticky='nsew')
    ToolTip(lbl_stat_pd, "power.tcl 統計：\n綠色 extra 為多定義網路，紅色 missing 為遺漏網路")
    paned_win = tk.PanedWindow(top, orient=tk.HORIZONTAL, sashrelief=tk.RAISED, bd=1)
    paned_win.pack(fill='both', expand=True, padx=8, pady=5)
    def make_column(title):
        lf = tk.LabelFrame(paned_win, text=title, font=("Helvetica", 9, "bold"))
        f_txt = tk.Frame(lf)
        f_txt.pack(fill='both', expand=True)
        sb = tk.Scrollbar(f_txt, orient='vertical')
        sb.pack(side='right', fill='y')
        txt = tk.Text(f_txt, bg="#F9F9F9", fg="black", yscrollcommand=sb.set)
        txt.pack(side='left', fill='both', expand=True)
        return lf, sb, txt
    lf1, sb1, txt1 = make_column("1. CDL Nets")
    lf2, sb2, txt2 = make_column("2. power_trace.tcl")
    lf3, sb3, txt3 = make_column("3. power.tcl")
    for lf in (lf1, lf2, lf3):
        paned_win.add(lf)
    paned_win.bind("<Map>", lambda e: top.after_idle(auto_equalize_columns))
    for txt in [txt1, txt2, txt3]:
        txt.tag_config("extra", foreground="#27AE60", font=("Helvetica", 10, "bold"))
        txt.tag_config("missing", foreground="#C0392B", font=("Helvetica", 10, "bold"))
        txt.tag_config("normal", foreground="black")
    for txt in (txt1, txt2):
        txt.tag_config("fold_header", foreground="#1F5F99", font=("Helvetica", 9, "bold"), underline=1)
        txt.tag_config("fold_child", foreground="black", lmargin1=14, lmargin2=14)
    texts = (txt1, txt2, txt3)
    def make_sb_cmd(owner):
        def _cmd(*args):
            if sync_scroll_var.get():
                for t in texts:
                    t.yview(*args)
            else:
                owner.yview(*args)
        return _cmd
    sb1.config(command=make_sb_cmd(txt1))
    sb2.config(command=make_sb_cmd(txt2))
    sb3.config(command=make_sb_cmd(txt3))
    def fast_mouse_scroll(event, text_widget):
        delta = getattr(event, 'delta', 0)
        event_num = getattr(event, 'num', 0)
        direction = 0
        wheel_steps = 1
        if delta:
            try:
                delta = int(delta)
            except Exception:
                delta = 0
            direction = -1 if delta > 0 else (1 if delta < 0 else 0)
            if abs(delta) >= 120:
                wheel_steps = max(1, abs(delta) // 120)
        elif event_num == 4:
            direction = -1
        elif event_num == 5:
            direction = 1
        if direction:
            targets = texts if sync_scroll_var.get() else (text_widget,)
            for t in targets:
                t.yview_scroll(direction * wheel_steps * 8, 'units')
        return "break"
    for text_widget, scroll_widget in ((txt1, sb1), (txt2, sb2), (txt3, sb3)):
        for event_widget in (text_widget, scroll_widget):
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                event_widget.bind(seq, lambda event, target=text_widget: fast_mouse_scroll(event, target))
    fold_tags_1 = []
    fold_tags_2 = []
    def selected_group_names(groups, selected_category):
        selected_names = []
        if selected_category in POWER_CHECK_VARIABLES:
            selected_variables = (selected_category,)
        else:
            selected_variables = POWER_CHECK_VARIABLES
        for variable_name in selected_variables:
            for net_name in groups.get(variable_name, []):
                _append_unique_ignore_case(selected_names, net_name)
        return selected_names
    def clear_fold_tags(text_widget, tag_names):
        for tag_name in tag_names:
            try:
                text_widget.tag_delete(tag_name)
            except Exception:
                pass
        del tag_names[:]
    def toggle_io_pad_group(fold_key):
        pos1 = txt1.yview()[0]
        pos2 = txt2.yview()[0]
        io_pad_fold_state[fold_key] = not io_pad_fold_state.get(fold_key, False)
        run_comparison()
        txt1.yview_moveto(pos1)
        txt2.yview_moveto(pos2)
        return "break"
    def insert_fold_group(text_widget, tag_names, wildcard_name, matched_names, keyword):
        visible_names = list(matched_names)
        if keyword and keyword not in wildcard_name.lower():
            visible_names = [n for n in matched_names if keyword in n.lower()]
        if not visible_names:
            return
        fold_key = wildcard_name.lower()
        is_collapsed = io_pad_fold_state.get(fold_key, False)
        marker = "[>]" if is_collapsed else "[v]"
        if len(visible_names) == len(matched_names):
            count_text = str(len(matched_names))
        else:
            count_text = "%d/%d" % (len(visible_names), len(matched_names))
        tag_name = "fold_click_%d" % len(tag_names)
        tag_names.append(tag_name)
        text_widget.tag_config(tag_name)
        text_widget.tag_bind(tag_name, "<Button-1>", lambda event, key=fold_key: toggle_io_pad_group(key))
        text_widget.tag_bind(tag_name, "<Enter>", lambda event, target=text_widget: target.config(cursor="hand2"))
        text_widget.tag_bind(tag_name, "<Leave>", lambda event, target=text_widget: target.config(cursor="xterm"))
        text_widget.insert('end', "%s %s (%s)\n" % (marker, wildcard_name, count_text), ("fold_header", tag_name))
        if not is_collapsed:
            for matched_name in visible_names:
                text_widget.insert('end', "    " + matched_name + "\n", "fold_child")
    def run_comparison(*args):
        for t in texts:
            t.delete("1.0", 'end')
        clear_fold_tags(txt1, fold_tags_1)
        clear_fold_tags(txt2, fold_tags_2)
        for key in diff_summary_data:
            diff_summary_data[key] = []
        kw = filter_var.get().strip().lower()
        selected_category = category_var.get().strip().upper()
        c_file = resolve_path(var_src_path.get())
        c_cell = match_subckt_name(c_file, chk_cell_var.get().strip()) or chk_cell_var.get().strip()
        all_cdl_nets = parse_cdl_cell_nets(c_file, c_cell)
        pt_groups = extract_power_check_groups_from_tcl_file(resolve_path(var_pwr_tcl.get()))
        raw_pt_nets = _flatten_power_check_groups(pt_groups)
        pt_index_matches = _find_power_check_index_matches(c_file, c_cell, raw_pt_nets)
        for pt_name in raw_pt_nets:
            for matched_name in pt_index_matches.get(pt_name, []):
                _append_unique_ignore_case(all_cdl_nets, matched_name)
        all_cdl_set = _lower_name_set(all_cdl_nets)
        pd_groups = extract_power_check_groups_from_tcl_file(resolve_path(var_pwr_tcl_drc.get()))
        raw_pd_nets = _flatten_power_check_groups(pd_groups)
        compare_name_set = _lower_name_set(raw_pt_nets + raw_pd_nets)
        raw_cdl_nets_for_power_tcl = [n for n in all_cdl_nets if n.lower() in compare_name_set]
        selected_pt_nets = selected_group_names(pt_groups, selected_category)
        selected_pd_nets = selected_group_names(pd_groups, "ALL")
        selected_compare_name_set = _lower_name_set(selected_pt_nets + selected_pd_nets)
        raw_cdl_nets = [n for n in all_cdl_nets if n.lower() in selected_compare_name_set]
        selected_index_names = []
        for pt_name in selected_pt_nets:
            matched_names = pt_index_matches.get(pt_name, [])
            if matched_names:
                selected_index_names.append(pt_name)
                for matched_name in matched_names:
                    _append_unique_ignore_case(raw_cdl_nets, matched_name)
        raw_cdl_nets = sorted(raw_cdl_nets, key=_power_check_natural_sort_key)
        selected_pt_display_nets = _expand_power_check_index_names(selected_pt_nets, pt_index_matches)
        io_pad_name_set = _lower_name_set(pt_groups.get("IO_PAD_NAMES", []))
        foldable_names = [n for n in selected_index_names if n.lower() in io_pad_name_set and '?' in n]
        fold_child_set = set()
        for wildcard_name in foldable_names:
            for matched_name in pt_index_matches.get(wildcard_name, []):
                fold_child_set.add(matched_name.lower())
        regular_cdl_nets = [n for n in raw_cdl_nets if n.lower() not in fold_child_set]
        cdl_nets = [n for n in regular_cdl_nets if kw in n.lower()] if kw else regular_cdl_nets
        regular_pt_nets = [n for n in selected_pt_display_nets if n.lower() not in fold_child_set]
        pt_nets = [n for n in regular_pt_nets if kw in n.lower()] if kw else regular_pt_nets
        pd_nets = [n for n in raw_pd_nets if kw in n.lower()] if kw else raw_pd_nets
        power_tcl_cdl_nets = [n for n in raw_cdl_nets_for_power_tcl if kw in n.lower()] if kw else raw_cdl_nets_for_power_tcl
        if not all_cdl_set:
            txt1.insert('end', "(CDL cell '%s' not found or has no nets)\n" % c_cell, "missing")
        for net_name in cdl_nets:
            txt1.insert('end', net_name + "\n", "normal")
        for wildcard_name in foldable_names:
            insert_fold_group(txt1, fold_tags_1, wildcard_name, pt_index_matches.get(wildcard_name, []), kw)
        for net_name in pt_nets:
            if all_cdl_set and net_name.lower() not in all_cdl_set:
                txt2.insert('end', "[+] " + net_name + "\n", "extra")
                diff_summary_data["pt_extra"].append(net_name)
            else:
                txt2.insert('end', net_name + "\n", "normal")
        for wildcard_name in foldable_names:
            insert_fold_group(txt2, fold_tags_2, wildcard_name, pt_index_matches.get(wildcard_name, []), kw)
        pt_set = _lower_name_set(selected_pt_display_nets)
        for net_name in cdl_nets:
            if net_name.lower() not in pt_set:
                txt2.insert('end', "[-] " + net_name + "\n", "missing")
                diff_summary_data["pt_missing"].append(net_name)
        pd_index_matches = _find_power_check_index_matches(c_file, c_cell, raw_pd_nets)
        for net_name in pd_nets:
            idx_hits = pd_index_matches.get(net_name, [])
            if idx_hits:
                # Wildcard such as IN<??> matched CDL pins: show it with its matches.
                txt3.insert('end', "%s (%d: %s)\n" % (net_name, len(idx_hits), ", ".join(idx_hits[:6]) + (" ..." if len(idx_hits) > 6 else "")), "normal")
            elif all_cdl_set and net_name.lower() not in all_cdl_set:
                txt3.insert('end', "[+] " + net_name + "\n", "extra")
                diff_summary_data["pd_extra"].append(net_name)
            else:
                txt3.insert('end', net_name + "\n", "normal")
        pd_set = _lower_name_set(_expand_power_check_index_names(raw_pd_nets, pd_index_matches))
        for net_name in power_tcl_cdl_nets:
            if net_name.lower() not in pd_set:
                txt3.insert('end', "[-] " + net_name + "\n", "missing")
                diff_summary_data["pd_missing"].append(net_name)
        lbl_stat_cdl.config(text="CDL: %d nets" % len(cdl_nets))
        for lbl, prefix, ek, mk, ok_color in ((lbl_stat_pt, "power_trace", "pt_extra", "pt_missing", "#16A085"),
                                             (lbl_stat_pd, "power.tcl", "pd_extra", "pd_missing", "#8E44AD")):
            bad = bool(diff_summary_data[ek] or diff_summary_data[mk])
            color = "#C0392B" if bad else ok_color
            lbl.config(text="%s: %d extra, %d missing" % (prefix, len(diff_summary_data[ek]), len(diff_summary_data[mk])),
                       fg=color, image=get_icon("warn" if bad else "check", color) or "")
    btn_pwr_help = tk.Button(f_top_ctrl, text="?", bitmap="question", bg="#E67E22", fg="#FFFFFF", width=22, pady=1)
    btn_pwr_help.pack(side='right', padx=(2, 4))
    ToolTip(btn_pwr_help, (
        "【Power Check 使用指引】\n"
        "• 比對 CDL 網表、power_trace.tcl 與 power.tcl 的電源/接地定義\n"
        "• CDL Cell：輸入/Get Cell 挑選，^ 帶入 Top (或與 Block 同名) 單元\n"
        "• Category：ALL / PWR / NEG / GND / IO_PAD 分類檢視\n"
        "• 綠色 [+]：此檔多定義、CDL 沒有  | 紅色 [-]：CDL 有但此檔遺漏\n"
        "• 點擊藍色底線標題可展開/折疊 Pad 群組；ESC 關閉"))
    btn_compare_refresh = tk.Button(f_top_ctrl, text="Compare / Refresh", command=run_comparison, bg="#5C7A95", fg="#FFFFFF", font=("Helvetica", 9, "bold"))
    btn_compare_refresh.pack(side='right', padx=2)
    chk_cell_var.trace('w', lambda *a: debounce("pc_compare", 250, run_comparison))
    filter_var.trace('w', lambda *a: debounce("pc_compare", 150, run_comparison))
    category_var.trace('w', run_comparison)
    run_comparison()
    for delay in (50, 150, 350):
        top.after(delay, auto_equalize_columns)

def get_2_levels_up(p):
    if not p:
        return ""
    p1 = os.path.dirname(os.path.abspath(p).rstrip('/'))
    p2 = os.path.dirname(p1)
    return p2 if p2 else p1

def get_custom_gds_dir(d_str):
    d_parts = [p for p in d_str.replace('\\', '/').split('/') if p]
    home_parts = [x for x in HOME_ROOT.split('/') if x]
    n = len(home_parts)
    if len(d_parts) >= n + 2 and d_parts[:n] == home_parts:
        return os.path.normpath(home_path(d_parts[n], d_parts[n + 1], "gds"))
    return os.path.join(get_2_levels_up(d_str), "gds")

# ---------------------------------------------------------------------------
# GDS discovery: personal <user>/<project>/gds, then block gds, then Dir.
# Files whose name contains the block name rank first, newest next.
# ---------------------------------------------------------------------------
def get_gds_search_dirs():
    dirs = []
    p = ui_val("project_var").strip()
    b = ui_val("block_var").strip()
    if p:
        dirs.append(home_path(get_current_username(), p, "gds"))
        if b:
            dirs.append(home_path(get_current_username(), p, "gds", b))
            dirs.append(home_path(p, "HARD_MACROS", b, "gds"))
    d_str = ui_val("de_var").strip()
    if d_str:
        dirs.append(get_custom_gds_dir(d_str))
        dirs.append(os.path.join(d_str, "gds"))
    out = []
    for d in dirs:
        d = os.path.normpath(d)
        if d not in out:
            out.append(d)
    return out

def find_gds_candidates():
    blk_l = ui_val("block_var").strip().lower()
    found = []
    seen = set()
    for d in get_gds_search_dirs():
        if not os.path.isdir(d):
            continue
        for f in list_dir_safe(d):
            if f.startswith('.') or not f.lower().endswith(('.gds', '.gds.gz', '.oas')):
                continue
            fp = os.path.join(d, f)
            if fp in seen or not os.path.isfile(fp):
                continue
            seen.add(fp)
            try:
                mt = os.path.getmtime(fp)
            except Exception:
                mt = 0
            base = f.lower().split('.')[0]
            score = 0
            if blk_l:
                if base == blk_l:
                    score += 200
                elif base.startswith(blk_l):
                    score += 120
                elif blk_l in base:
                    score += 60
            found.append((score, mt, fp))
    found.sort(key=lambda x: (-x[0], -x[1]))
    return [x[2] for x in found]

def compute_gds_candidates():
    gds_files = find_gds_candidates()
    dirs = [d for d in get_gds_search_dirs() if os.path.isdir(d)]
    fallback = dirs[0] if dirs else (get_gds_search_dirs() or [""])[0]
    return gds_files, fallback

def update_layout_gds_candidates(force=False, precomputed=None):
    gds_files, fallback = precomputed if precomputed is not None else compute_gds_candidates()
    if gds_files:
        cur = resolve_path(var_layout_path.get())
        default_val = cur if (cur in gds_files and not force) else gds_files[0]
        update_option_menu(om_gds, var_gds_select, gds_files, default_val=default_val)
        use_gds_var.set(1)
        toggle_gds_menu()
        auto_set(var_layout_path, default_val, "layout_path", force=force)
    else:
        use_gds_var.set(0)
        toggle_gds_menu()
        cur = resolve_path(var_layout_path.get())
        if force or not cur or not os.path.isfile(cur):
            auto_set(var_layout_path, fallback, "layout_path", force=True)

_last_embed_state = {}

def snapshot_state():
    global _last_embed_state
    _last_embed_state = {
        'src_path': var_src_path.get(), 'src_pri': var_src_pri.get(),
        'layout_path': var_layout_path.get(), 'layout_pri': var_layout_pri.get(),
        'pwr_tcl': var_pwr_tcl.get(), 'pwr_tcl_drc': var_pwr_tcl_drc.get(),
        'cold_pwr': var_cold_pwr.get(), 'pwr_name': var_pwr_name.get(),
        'gnd_name': var_gnd_name.get(), 'gds_sel': var_gds_select.get(), 'v_val': var_v.get()
    }

def restore_state():
    if not _last_embed_state:
        return
    with AutoFill():
        var_src_path.set(_last_embed_state.get('src_path', ''))
        var_src_pri.set(_last_embed_state.get('src_pri', ''))
        var_layout_path.set(_last_embed_state.get('layout_path', ''))
        var_layout_pri.set(_last_embed_state.get('layout_pri', ''))
        var_pwr_tcl.set(_last_embed_state.get('pwr_tcl', ''))
        var_pwr_tcl_drc.set(_last_embed_state.get('pwr_tcl_drc', ''))
        var_cold_pwr.set(_last_embed_state.get('cold_pwr', ''))
        var_pwr_name.set(_last_embed_state.get('pwr_name', ''))
        var_gnd_name.set(_last_embed_state.get('gnd_name', ''))
        var_v.set(_last_embed_state.get('v_val', 'DISABLE'))
    check_embed_statuses()

def on_update_undo_click():
    if btn_update_undo.cget("text") == "Undo":
        restore_state()
        btn_update_undo.config(text="Re-detect", fg="#000000")
        log("> Undo: Restored to previous manual state.")
    else:
        snapshot_state()
        reset_and_prefill()
        btn_update_undo.config(text="Undo", fg="#C0392B")
    recolor_button_icon(btn_update_undo)

def _compute_smart_scan(force, cur_src_auto):
    """Worker thread: all directory walking / CDL reading. Returns a plan."""
    plan = {"gds": compute_gds_candidates(), "cdl": "", "cdl_log": "", "pt": "", "pd": "", "top": ""}
    p = ui_val("project_var").strip()
    b = ui_val("block_var").strip()
    d_str = ui_val("de_var").strip()
    curr_sp = resolve_path(ui_val("var_src_path"))
    sp_missing = not curr_sp or not os.path.isfile(curr_sp)
    if p:
        rd = ui_val("rd_name_var").strip()
        if rd and rd.upper() != "ALL" and os.path.isdir(home_path(p, "FROM_DESIGN", rd)):
            fd_dir = home_path(p, "FROM_DESIGN", rd)
        else:
            fd_dir = home_path(p, "FROM_DESIGN")
        if not os.path.isdir(fd_dir):
            return plan
        # Without a block name any pick is a guess (it used to grab other blocks' CDL).
        if b and (force or sp_missing or cur_src_auto):
            depth = 4 if fd_dir.endswith("FROM_DESIGN") else 5
            cands = collect_files([fd_dir], _is_netlist_name, max_depth=depth, limit=4000)
            ranked = rank_netlists(cands, b, verify_subckt=True, verify_top=3)
            if ranked and ranked[0][0] > 150:
                plan["cdl"] = ranked[0][2]
                plan["cdl_log"] = "> Auto CDL for %s: %s" % (b, ranked[0][2])
        ref = plan["cdl"] or (curr_sp if not sp_missing else "") or fd_dir
    else:
        fd_dir = os.path.join(get_2_levels_up(d_str), "FROM_DESIGN") if d_str else ""
        if not fd_dir or not os.path.isdir(fd_dir):
            return plan
        if force or sp_missing:
            plan["cdl"] = find_newest_sp_file(fd_dir) or ""
        ref = plan["cdl"] or (curr_sp if not sp_missing else "") or fd_dir
    plan["pt"] = find_tcl_near(ref, "trace") or ""
    plan["pd"] = find_tcl_near(ref, "power") or ""
    if plan["cdl"]:
        # Warm the parse cache so fill_top_cell on the UI thread is instant.
        plan["top"] = get_top_subckt(plan["cdl"], prefer_name=b) or ""
    return plan

def _apply_smart_scan(plan, force):
    if not plan:
        return
    update_layout_gds_candidates(force=force, precomputed=plan["gds"])
    if plan["cdl"] and auto_set(var_src_path, plan["cdl"], "src_path", force=force):
        if plan["cdl_log"]:
            log(plan["cdl_log"])
        fill_top_cell(force=False)
    for var, key, val, name in ((var_pwr_tcl, "pwr_tcl", plan["pt"], "power_trace.tcl"),
                                (var_pwr_tcl_drc, "pwr_tcl_drc", plan["pd"], "power.tcl")):
        cur = resolve_path(var.get())
        if val and (force or not cur or not os.path.isfile(cur)) and auto_set(var, val, key, force=force):
            log("> Auto found %s: %s" % (name, val))
    check_embed_statuses()

_smart_scan_token = [0]

def smart_scan_from_dir(force=False):
    """Auto-fill GDS/CDL/TCL in the background; only the newest request applies."""
    if not de_var.get().strip() and not project_var.get().strip():
        return
    if skip_overwrite_var.get() == 1 and not force:
        return
    _smart_scan_token[0] += 1
    tok = _smart_scan_token[0]
    cur_src_auto = _auto_values.get("src_path") == var_src_path.get().strip()
    pending_lbls = []
    for var, lbl_name in ((var_src_path, "lbl_src_status"), (var_layout_path, "lbl_layout_status"),
                          (var_pwr_tcl, "lbl_pwr_tcl_status"), (var_pwr_tcl_drc, "lbl_pwr_tcl_drc_status")):
        cur = resolve_path(var.get())
        if force or not cur or not os.path.exists(cur):
            pending_lbls.append(globals()[lbl_name])
    busy_begin("smart", "CDL / TCL / GDS", pending_lbls)
    def done(plan):
        if tok == _smart_scan_token[0]:
            busy_end("smart")
            _apply_smart_scan(plan, force)
    run_in_background(capture_ui_snapshot(), lambda: _compute_smart_scan(force, cur_src_auto), done)

def auto_update_paths_from_proj(force=False):
    smart_scan_from_dir(force=force)

def brw_layout_path():
    curr = resolve_path(var_layout_path.get())
    init_dir = os.path.dirname(curr) if os.path.isfile(curr) else (curr if os.path.isdir(curr) else os.getcwd())
    sel = fd.askopenfilename(initialdir=init_dir, filetypes=[("GDS files", "*.gds *.gds.gz *.oas"), ("All files", "*")])
    if not sel:
        sel = fd.askdirectory(initialdir=init_dir)
    if not sel:
        return
    sel = safe_unicode(sel)
    p_dir = sel if os.path.isdir(sel) else os.path.dirname(sel)
    gds_files = sorted([os.path.join(p_dir, f) for f in list_dir_safe(p_dir) if f.lower().endswith(('.gds', '.gds.gz', '.oas')) and not f.startswith('.')])
    if gds_files:
        default_val = sel if sel in gds_files else gds_files[0]
        update_option_menu(om_gds, var_gds_select, gds_files, default_val=default_val)
        use_gds_var.set(1)
        toggle_gds_menu()
        var_layout_path.set(default_val)
    else:
        var_layout_path.set(sel)
        use_gds_var.set(0)
        toggle_gds_menu()

def brw_file(entry_var, filetypes=None):
    curr = resolve_path(entry_var.get())
    init_dir = os.path.dirname(curr) if os.path.isfile(curr) else (curr if os.path.isdir(curr) else os.getcwd())
    if filetypes is None:
        filetypes = [("TCL / Script files", "*.tcl *.TCL *.t *.T"), ("All files", "*")]
    sel = fd.askopenfilename(initialdir=init_dir, filetypes=filetypes)
    if sel:
        entry_var.set(safe_unicode(sel))

def popup_select_candidate_tcl(target_var, title="Select TCL File"):
    ref_p = target_var.get().strip() or var_src_path.get().strip() or de_var.get().strip()
    kind = "trace" if "trace" in title.lower() else "power"
    blk_l = block_var.get().strip().lower()
    candidates = []
    seen = set()
    for order, sd in enumerate(get_extended_search_dirs(ref_p)):
        for f in list_dir_safe(sd):
            if f.startswith('.') or not f.lower().endswith(('.tcl', '.t')):
                continue
            fp = os.path.join(sd, f).replace('\\', '/')
            if fp in seen or not os.path.isfile(fp):
                continue
            seen.add(fp)
            candidates.append((-_tcl_kind_match(f, kind, blk_l), order, fp))
    if not candidates:
        brw_file(target_var)
        return
    candidates.sort()
    items = [c[2] for c in candidates]
    top = open_list_picker(title + " (best match first)", items, lambda chosen: target_var.set(chosen), geometry="720x420")
    tk.Button(top, text="Browse Other File...", command=lambda: (top.destroy(), brw_file(target_var)), bg="#2980B9", fg="#FFFFFF").pack(fill='x', padx=5, pady=(0, 5))
    auto_iconize(top)

def brw_sch_copy_source():
    curr = resolve_path(var_laker_copy_src.get())
    init_dir = os.path.dirname(curr) if os.path.isfile(curr) else (curr if os.path.isdir(curr) else os.getcwd())
    sel = fd.askopenfilename(initialdir=init_dir, title="Select SCH folder or TAR archive", filetypes=[("TAR archives", "*.tar *.tar.gz *.tgz *.tar.bz2"), ("All files", "*")])
    if not sel:
        sel = fd.askdirectory(initialdir=init_dir, title="Select SCH source folder")
    if sel:
        var_laker_copy_src.set(safe_unicode(sel))

def brw_src_path():
    curr = resolve_path(var_src_path.get())
    init_dir = os.path.dirname(curr) if os.path.isfile(curr) else (curr if os.path.isdir(curr) else os.getcwd())
    sel = fd.askopenfilename(
        initialdir=init_dir,
        filetypes=[
            ("CDL / SP files", "*.cdl *.CDL *.sp *.SP *.cir *.CIR *.net *.NET *.spi *.SPI *.spice *.SPICE"),
            ("All files", "*")
        ]
    )
    if not sel:
        sel = fd.askdirectory(initialdir=init_dir)
    if sel:
        var_src_path.set(safe_unicode(sel))

def format_size_bytes(num_bytes):
    if num_bytes < 1024:
        return "%d B" % num_bytes
    elif num_bytes < 1048576:
        return "%.1f KB" % (num_bytes / 1024.0)
    elif num_bytes < 1073741824:
        return "%.1f MB" % (num_bytes / 1048576.0)
    return "%.2f GB" % (num_bytes / 1073741824.0)

def launch_pdf_file(pdf_path):
    if not pdf_path:
        mb.showwarning("Warning", "PDF path is empty.")
        return False
    abs_p = os.path.abspath(pdf_path)
    if not os.path.isfile(abs_p):
        mb.showerror("Error", "PDF file not found:\n" + abs_p)
        return False
    viewers = ["xdg-open", "evince", "okular", "qpdfview", "atril", "xpdf", "acroread", "firefox", "google-chrome", "chromium"]
    for v in viewers:
        devnull = None
        try:
            devnull = open(os.devnull, 'wb')
            proc = sp.Popen([v, abs_p], stdin=devnull, stdout=devnull, stderr=devnull, close_fds=True)
            time.sleep(0.12)
            if proc.poll() is not None and proc.returncode != 0:
                continue
            log("> Launched PDF using " + v + ": " + abs_p)
            return True
        except Exception:
            continue
        finally:
            if devnull:
                try:
                    devnull.close()
                except Exception:
                    pass
    mb.showerror("Launch Error", "Could not find a working PDF viewer (evince, okular, xdg-open, acroread).\nFile: " + abs_p)
    return False

def open_pdf_picker(path_var):
    raw_val = path_var.get() if hasattr(path_var, 'get') else safe_unicode(path_var)
    p = resolve_path(raw_val.strip())
    if p and os.path.isfile(p) and p.lower().endswith('.pdf'):
        launch_pdf_file(p)
        return
    p_dir = p if (p and os.path.isdir(p)) else (os.path.dirname(p) if (p and os.path.isdir(os.path.dirname(p))) else "")
    found = collect_files([p_dir], lambda f: f.lower().endswith('.pdf'), max_depth=3) if p_dir else []
    if not found:
        if mb.askyesno("PDF Picker", "No .pdf files found in:\n" + (p_dir or "specified path") + "\n\nBrowse for a PDF file manually?"):
            chosen = fd.askopenfilename(initialdir=p_dir or os.path.expanduser("~"), title="Select Design Rule PDF", filetypes=[("PDF files", "*.pdf *.PDF"), ("All files", "*")])
            if chosen:
                launch_pdf_file(chosen)
        return
    items = []
    for fp in found:
        try:
            sz = os.path.getsize(fp)
        except Exception:
            sz = 0
        items.append((sz, fp))
    items.sort(key=lambda x: (-x[0], x[1].lower()))
    display = []
    mapping = {}
    for i, (sz, fp) in enumerate(items):
        label = "[%s%9s] %s" % ("MAX " if i == 0 else "    ", format_size_bytes(sz), os.path.relpath(fp, p_dir))
        display.append(label)
        mapping[label] = fp
    open_list_picker("Select PDF Document (" + p_dir + ")", display, lambda lab: launch_pdf_file(mapping.get(lab, "")), geometry="680x420")

def toggle_gds_menu():
    if use_gds_var.get() == 1:
        entry_layout_path.pack_forget()
        om_gds.pack(side='left', fill='x', expand=True)
    else:
        om_gds.pack_forget()
        entry_layout_path.pack(side='left', fill='x', expand=True)

def on_gds_select_change(*args):
    sel = var_gds_select.get()
    if sel and os.path.isfile(sel) and var_layout_path.get() != sel:
        var_layout_path.set(sel)

def parse_cfg_file_dict(filepath):
    res = {}
    if not filepath or not os.path.isfile(filepath):
        return res
    for line in read_lines(filepath):
        line_s = line.strip()
        if "=" not in line_s or line_s.startswith("//") or line_s.startswith("#"):
            continue
        k, v = line_s.split("=", 1)
        k = k.strip().upper()
        v = v.strip()
        if ";" in v:
            v = v.split(";")[0].strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("\"", "'"):
            v = v[1:-1].strip()
        res[k] = v
    return res

def get_cfg_value(cfg_dict, *keys):
    """Return the first non-empty CFG value, accepting common key aliases."""
    for key in keys:
        value = safe_unicode(cfg_dict.get(safe_unicode(key).upper(), "")).strip()
        if value:
            return value
    return ""

def load_cfg_file():
    curr = de_var.get().strip()
    init_dir = curr if os.path.isdir(curr) else os.getcwd()
    sel = fd.askopenfilename(initialdir=init_dir, filetypes=[("CFG files", "*.cfg"), ("All files", "*")])
    if not sel or not os.path.isfile(sel):
        return
    apply_cfg_dict(parse_cfg_file_dict(safe_unicode(sel)))
    log("> Loaded CFG from " + safe_unicode(sel))

def apply_cfg_dict(cfg_dict):
    if not cfg_dict:
        return
    mapping = (
        (("EMBED.CVARPWR",), var_cold_pwr), (("EMBED.PCVARPWR",), var_pwr_name),
        (("EMBED.GCVARPWR",), var_gnd_name), (("EMBED.LAYOUTPATH", "LAYOUTPATH"), var_layout_path),
        (("EMBED.LAYOUTPRIMARY", "LAYOUTPRIMARY"), var_layout_pri),
        (("EMBED.SOURCEPATH", "EMBED.CDLPATH", "SOURCEPATH", "CDLPATH"), var_src_path),
        (("EMBED.SOURCEPRIMARY", "EMBED.CDLPRIMARY", "SOURCEPRIMARY"), var_src_pri),
        (("POWER_TRACE_TCL_LOCATION", "EMBED.POWERTRACETCL"), var_pwr_tcl),
        (("POWER_TCL_DRC_LOCATION",), var_pwr_tcl_drc), (("EMBED.EN_VIRTUAL_CON",), var_v),
    )
    with AutoFill():
        for keys, var in mapping:
            v = get_cfg_value(cfg_dict, *keys)
            if v:
                var.set(v)
    # CFG values are user-intent: never auto-overwrite them afterwards.
    for k in ("src_path", "layout_path", "pwr_tcl", "pwr_tcl_drc"):
        _auto_values.pop(k, None)
    lp = resolve_path(var_layout_path.get())
    if lp and os.path.isfile(lp):
        use_gds_var.set(0)
        toggle_gds_menu()
    f_val = get_cfg_value(cfg_dict, "FOUNDRY")
    if f_val and f_val in get_f_opts():
        var_f.set(f_val)
    for key, var in (("PROCESS", var_p), ("PROCTYPE", var_t), ("CONDITION", var_c)):
        v = get_cfg_value(cfg_dict, key)
        if v:
            var.set(v)
    update_rd_from_source_path()
    check_embed_statuses()
    update_cfg_text_from_vars(force=True)

def _find_cfg_file_in_folder(folder_path):
    """Return the preferred CFG file in a folder, or an empty string."""
    run_cfg = os.path.join(folder_path, "dvgui_run.cfg")
    std_cfg = os.path.join(folder_path, "dvgui.cfg")
    try:
        if os.path.isfile(run_cfg) and os.path.getsize(run_cfg) > 0:
            return run_cfg
    except Exception:
        pass
    if os.path.isfile(std_cfg):
        return std_cfg
    cfg_files = sorted([os.path.join(folder_path, f) for f in list_dir_safe(folder_path)
                        if not f.startswith('.') and f.lower().endswith('.cfg') and os.path.isfile(os.path.join(folder_path, f))],
                       key=lambda path: os.path.basename(path).lower())
    return cfg_files[0] if cfg_files else ""

def _import_folders_from_cfg(d_str):
    """Import direct subfolders containing a CFG, then always append gds/."""
    cfg_folders = []
    for folder_name in sorted(list_dir_safe(d_str), key=lambda value: value.lower()):
        if folder_name.startswith('.') or folder_name.lower() == 'gds':
            continue
        folder_path = os.path.join(d_str, folder_name)
        if os.path.isdir(folder_path) and _find_cfg_file_in_folder(folder_path):
            cfg_folders.append(folder_name)
    imported_items = [name.rstrip('/') + '/' for name in cfg_folders] + ['gds/']
    folders_text = " ".join(imported_items)
    fe.delete(0, 'end')
    fe.insert(0, folders_text)
    save_input_history_entry("folders", folders_text)
    update_dynamic_folder_ui()
    update_clean_button_visibility()
    log("> Imported Folders from CFG: " + folders_text)
    return cfg_folders

_auto_loaded_dirs = set()

def auto_load_cfg_for_dir(force=False):
    """Load dvgui_run.cfg (or dvgui.cfg) automatically, once per Dir."""
    try:
        if not auto_load_cfg_var.get() and not force:
            return False
    except NameError:
        return False
    d_str = de_var.get().strip()
    if not d_str or not os.path.isdir(d_str):
        return False
    key = os.path.abspath(d_str)
    if key in _auto_loaded_dirs and not force:
        return False
    has_cfg = [f for f in list_dir_safe(d_str)
               if not f.startswith('.') and os.path.isdir(os.path.join(d_str, f)) and _find_cfg_file_in_folder(os.path.join(d_str, f))]
    if not has_cfg:
        return False
    _auto_loaded_dirs.add(key)
    log("> Auto Load CFG: " + d_str)
    load_in_cfg()
    return True

def load_cfg_from_cwd():
    """Started inside a verification folder: load its dvgui_run.cfg, else dvgui.cfg."""
    cwd = os.getcwd()
    run_cfg = os.path.join(cwd, "dvgui_run.cfg")
    std_cfg = os.path.join(cwd, "dvgui.cfg")
    target = run_cfg if (os.path.isfile(run_cfg) and os.path.getsize(run_cfg) > 0) else (std_cfg if os.path.isfile(std_cfg) else "")
    if not target:
        return False
    apply_cfg_dict(parse_cfg_file_dict(target))
    log("> Auto Load CFG from start folder: " + target)
    return True

def load_in_cfg():
    d_str = de_var.get().strip()
    if not d_str or not os.path.isdir(d_str):
        log("> Error: Invalid Dir path.")
        return
    cfg_folders = _import_folders_from_cfg(d_str)
    preferred_names = ['lvs', 'drc'] + [name for name in cfg_folders if name.lower() not in ('lvs', 'drc', 'focalcheck')]
    chosen_cfg = ""
    for folder_name in preferred_names:
        folder_path = os.path.join(d_str, folder_name)
        if os.path.isdir(folder_path):
            chosen_cfg = _find_cfg_file_in_folder(folder_path)
            if chosen_cfg:
                break
    if chosen_cfg:
        apply_cfg_dict(parse_cfg_file_dict(chosen_cfg))
        log("> Loaded in CFG from " + chosen_cfg)
    else:
        log("> Warning: No valid .cfg found in imported folders under " + d_str)
    foc_dir = os.path.join(d_str, "focalcheck")
    if os.path.isdir(foc_dir):
        chosen_foc = _find_cfg_file_in_folder(foc_dir)
        if chosen_foc:
            v = get_cfg_value(parse_cfg_file_dict(chosen_foc), "POWER_TRACE_TCL_LOCATION", "EMBED.POWERTRACETCL")
            if v:
                with AutoFill():
                    var_pwr_tcl.set(v)
                log("> Loaded power_trace.tcl setting from " + chosen_foc)
    update_rd_from_source_path()
    check_embed_statuses()

def update_in_button_visibility():
    d_str = de_var.get().strip()
    has_target = False
    if d_str and os.path.isdir(d_str):
        for folder_name in list_dir_safe(d_str):
            folder_path = os.path.join(d_str, folder_name)
            if not folder_name.startswith('.') and os.path.isdir(folder_path) and _find_cfg_file_in_folder(folder_path):
                has_target = True
                break
    if has_target and mode_var.get() not in ("laker", "verify"):
        if not btn_in.winfo_ismapped():
            btn_in.pack(side='right', padx=2, before=btn_load_cfg)
    else:
        btn_in.pack_forget()

def update_top_rd_status():
    pass

def parse_dir_for_fp(force=False):
    if not smart_var.get() and not force:
        return
    d = de_var.get().strip()
    if not d:
        return
    parts = [p for p in d.replace('\\', '/').split('/') if p]
    foundry_map = {'f': "POWERCHIP", 'n': "NEXCHIP", 'h': "HLMC", 'u': "UMC", 'b': "UMC"}
    process_map = {'f': "55nm", 'h': "28nm", 'g': "40nm", 'w': "90nm"}
    for part in reversed(parts):
        if re.match(r'^[a-zA-Z]{3}[0-9]{3}$', part):
            foundry = foundry_map.get(part[1].lower(), "")
            process = process_map.get(part[2].lower(), "")
            updated = False
            if foundry and var_f.get() != foundry and foundry in get_f_opts():
                var_f.set(foundry)
                updated = True
            if process and var_p.get() != process:
                p_opts = get_subdirs(get_p_path())
                if process in p_opts or p_opts == [""]:
                    var_p.set(process)
                    updated = True
            if updated:
                update_cfg_text_from_vars(force=True)
            break

_dir_check_timer = None

def on_key_release_dir(event=None):
    debounce("dir_check", 350, check_dir_status)

def check_dir_status(*args, **kwargs):
    force_smart = kwargs.get("force_smart", False)
    d = de_var.get().strip()
    if dir_mode_var.get() == "rule":
        parse_dir_path_to_rule(d)
    if not d or not os.path.isdir(d):
        p = project_var.get().strip()
        b = block_var.get().strip()
        if p and b and os.path.isdir(home_path(p, "HARD_MACROS")):
            status_label(lbl_dir_status, "new", "New")
        else:
            status_label(lbl_dir_status, "err", "Err")
    else:
        owner = path_owner_or_unknown(d)
        if owner in (get_current_username(), "unknown"):
            status_label(lbl_dir_status, "ok", "OK")
        else:
            status_label(lbl_dir_status, "err", owner)
    if smart_var.get() == 1 or force_smart:
        parse_dir_for_fp(force=force_smart)
        if skip_overwrite_var.get() == 0 or force_smart:
            smart_scan_from_dir(force=force_smart)
    check_embed_statuses()
    update_in_button_visibility()
    update_clean_button_visibility()

def parse_dir_path_to_rule(d_str):
    if not d_str:
        return
    parts = [x for x in d_str.replace('\\', '/').split('/') if x]
    home_parts = [x for x in HOME_ROOT.split('/') if x]
    n = len(home_parts)
    if len(parts) >= n + 3 and parts[:n] == home_parts and parts[n + 1] == 'HARD_MACROS':
        p = parts[n]
        b = parts[n + 2]
        if project_var.get() != p:
            project_var.set(p)
        if block_var.get() != b:
            block_var.set(b)

def reset_and_prefill():
    set_def_cfg()
    _auto_values.clear()
    check_dir_status(force_smart=True)
    fill_top_cell(force=True)
    parse_and_fill_power_tcl(quiet=True)
    log("> Reset and pre-filled parameters from Dir / Project / Block.")

def generate_single_cfg(fn, work_path):
    fn_lower = fn.lower().strip("/")
    v_type = "0"
    if any(k in fn_lower for k in ["drc", "ant", "focalcheck"]):
        v_type = "1"
    elif "erc" in fn_lower:
        v_type = "2"
    cal_ver = "2022.4_16.8" if "lvs" in fn_lower else "2025.4_18.11"
    if "focalcheck" in fn_lower:
        f_val = "ALL"
        p_val = "FOCAL_CHECK"
        t_val = var_f.get()
        c_val = var_fc.get()
        cf_file = var_fc_comfile.get()
        comfile_path = os.path.join(BASE_FC_DIR, t_val, c_val, cf_file) if (t_val and c_val and cf_file) else ""
    else:
        f_val = var_f.get()
        p_val = var_p.get()
        t_val = var_t.get()
        c_val = var_c.get()
        cf_var = folder_comfile_vars.get(fn_lower)
        cf_file = cf_var.get() if cf_var is not None else ""
        comfile_path = os.path.join(BASE_CMD_DIR, f_val, p_val, t_val, c_val, cf_file) if (f_val and p_val and t_val and c_val and cf_file) else ""
    lines = [
        "// DVGUI Configuration file",
        "VeriTool = 0;",
        "QueueMode = 1;",
        "WorkDir = " + work_path + ";",
        "VeriType = " + v_type + ";",
        "CalibreVer = " + cal_ver + ";",
        "Platform = 64;",
        "CPUs = 8;",
        "Machine = ;",
        "Foundry = " + f_val + ";",
        "Process = " + p_val + ";",
        "ProcType = " + t_val + ";",
        "Condition = " + c_val + ";",
        "ComFile = " + comfile_path + ";",
        "EMBED.CVarPwr = " + var_cold_pwr.get() + "; ERC COLD POWER NAME",
        "EMBED.D_CELL = ; EXCLUDE CELL",
        "EMBED.PCVarPwr = " + var_pwr_name.get() + "; LVS POWER NAME",
        "EMBED.GCVarPwr = " + var_gnd_name.get() + "; LVS GROUND NAME",
        "EMBED.LayoutPath = " + resolve_path(var_layout_path.get()) + "; LAYOUT PATH",
        "EMBED.LayoutPrimary = " + var_layout_pri.get() + "; LAYOUT PRIMARY",
        "EMBED.SourcePath = " + resolve_path(var_src_path.get()) + "; SOURCE PATH",
        "EMBED.SourcePrimary = " + var_src_pri.get() + "; SOURCE PRIMARY",
        "EMBED.LvsFilterRV = 1; LVS FILTER Resistor Value",
        "EMBED.PathChk4Opts = NOFLOAT; Add PATH CHECK 4 Filter Options",
        "power_trace_tcl_location = " + resolve_path(var_pwr_tcl.get()) + ";"
    ]
    if fn_lower == "lvs":
        lines.append("EMBED.EN_VIRTUAL_CON = " + var_v.get() + "; ITEM-A<A-1,A-2> Use Virtual Connect?")
    if not comfile_path:
        log("> Warning: [%s] ComFile is empty (check F/P/T/C and comFile menu)." % fn_lower)
    return '\n'.join(lines) + '\n'

def write_text_file(path, text, mode_bits=None):
    f = open(path, "wb")
    try:
        f.write(safe_unicode(text).encode('utf-8'))
        f.flush()
    finally:
        f.close()
    if mode_bits is not None:
        try:
            os.chmod(path, mode_bits)
        except Exception as e:
            log("> chmod error: " + safe_unicode(e))

def update_preview_cfg(*args):
    if mode_var.get() != "text":
        return
    sel_fn = preview_folder_var.get()
    if not sel_fn:
        return
    d_str = de_var.get().strip()
    work_path = os.path.join(d_str, sel_fn) if d_str else sel_fn
    tc.delete("1.0", 'end')
    tc.insert("1.0", generate_single_cfg(sel_fn, work_path))

def check_path_status(path_str, label_widget):
    p = resolve_path(path_str.strip())
    if not p:
        status_label(label_widget, "none")
        return
    if " " in p:
        for pt in p.split():
            if pt.startswith("/"):
                p = pt
                break
    if os.path.exists(p):
        status_label(label_widget, "ok", "OK")
    elif p.startswith(HOME_ROOT.rstrip('/') + "/"):
        status_label(label_widget, "new", "New")
    else:
        status_label(label_widget, "err", "Err")

def check_tf_file_status(tf_path, label_widget):
    p = resolve_path(tf_path.strip())
    p_name = project_var.get().strip()
    user_tf_dir = home_path(get_current_username(), p_name, "tf") if p_name else ""
    if not p or not os.path.exists(p):
        status_label(label_widget, "err", "Err")
        return
    if not user_tf_dir or not os.path.isdir(user_tf_dir):
        status_label(label_widget, "new", "NEW")
        return
    src_files = [f for f in list_dir_safe(p) if f.endswith('.tf')] if os.path.isdir(p) else [os.path.basename(p)]
    user_files = set([f for f in list_dir_safe(user_tf_dir) if not f.startswith('.')])
    if src_files and all([sf in user_files for sf in src_files]):
        status_label(label_widget, "same", "Same")
    else:
        status_label(label_widget, "new", "NEW")

_in_laker_update = False

DR_ROOT = os.environ.get("DVGUI_DR_ROOT", "/eda/lib4/NEW_PROCESS_EVAL")
CLIB_ROOT = os.path.dirname(BASE_CMD_DIR.rstrip('/'))
TF_ROOT = os.path.join(BASE_CMD_DIR, "TF", "LAKER_V3")
_laker_cands = {"dr": [], "tf": [], "pdk": [], "udd": []}
_laker_last_inputs = [None]

def _name_tokens(name):
    return [t for t in re.split(r'[^a-z0-9]+', safe_unicode(name).lower()) if t]

def _digits(text):
    d = re.sub(r'[^0-9]', '', safe_unicode(text))
    return d.lstrip('0') or ('0' if d else '')

def _metal_count(m_val):
    m = re.search(r'(\d+)\s*m$', safe_unicode(m_val).lower())
    return m.group(1) if m else ""

def score_tech_name(name, want):
    """Score a directory/file name against foundry conditions.
    want: [(role, value, weight)]; roles: f, p, t, c, m. Exact token > numeric
    process match > substring. Leftover unknown tokens cost a little so the
    closest name wins; a different metal count is penalised."""
    toks = _name_tokens(name)
    low = safe_unicode(name).lower()
    used = set()
    score = 0.0
    for role, val, weight in want:
        v = safe_unicode(val).strip().lower()
        if not v:
            continue
        if role == 'm':
            mc = _metal_count(v)
            hit = [t for t in toks if t == v or (mc and re.match(r'^(\d+p)?' + mc + r'l?m$', t))]
            other = [t for t in toks if re.match(r'^(\d+p)?\d+l?m$', t) and t not in hit]
            if hit:
                score += weight
                used.update(hit)
            elif other:
                score -= weight
            continue
        if v in toks:
            score += weight
            used.add(v)
            continue
        if role == 'p':
            vd = _digits(v)
            num_hits = [t for t in toks if vd and re.search(r'\d', t) and _digits(t) == vd]
            if num_hits:
                score += weight * 0.8
                used.update(num_hits)
                continue
        vt = _name_tokens(v)
        if len(vt) > 1 and all([x in toks for x in vt]):
            score += weight
            used.update(vt)
        elif len(v) >= 2 and v in low:
            score += weight * 0.5
    score -= 0.5 * len([t for t in toks if t not in used])
    return score

def _ci_child(parent, name):
    """Case-insensitive child lookup; returns full path or ''."""
    if not parent or not name or not os.path.isdir(parent):
        return ""
    exact = os.path.join(parent, name)
    if os.path.exists(exact):
        return exact
    nl = name.lower()
    for c in list_dir_safe(parent):
        if c.lower() == nl:
            return os.path.join(parent, c)
    return ""

def _subdirs_upto(base, depth):
    out = []
    level = [base]
    for _d in range(depth):
        nxt = []
        for d in level:
            for c in list_dir_safe(d):
                full = os.path.join(d, c)
                if not c.startswith('.') and c.lower() not in GARBAGE_DIRS and os.path.isdir(full):
                    nxt.append(full)
        out.extend(nxt)
        level = nxt
    return out

def _laker_want():
    f, p, t, c, m = [ui_val(n).strip() for n in ("var_f", "var_p", "var_t", "var_c", "var_m")]
    return f, [('p', p, 40), ('t', t, 20), ('c', c, 20), ('m', m, 10)]

def _rank(cands):
    cands.sort(key=lambda x: (-x[0], -x[2]))
    return cands

def find_laker_dr():
    f, want = _laker_want()
    base = _ci_child(DR_ROOT, f) or DR_ROOT
    cands = []
    for d in _subdirs_upto(base, 2):
        if os.path.basename(d).lower() == 'dr':
            continue
        rel = os.path.relpath(d, base)
        sc = score_tech_name(rel, want)
        dr = _ci_child(d, "DR")
        if dr and os.path.isdir(dr):
            sc += 15
        else:
            continue
        cands.append((sc, dr.rstrip('/') + '/', os.path.getmtime(d)))
    return _rank(cands)

def find_laker_tf():
    f, want = _laker_want()
    base = _ci_child(TF_ROOT, f) or TF_ROOT
    file_want = [('m', want[3][1], 30), ('t', want[1][1], 8), ('c', want[2][1], 8)]
    cands = []
    for d in [base] + _subdirs_upto(base, 2):
        tfs = [x for x in list_dir_safe(d) if x.lower().endswith('.tf') and not x.startswith('.')]
        if not tfs:
            continue
        dsc = score_tech_name(os.path.relpath(d, base), want) if d != base else -5
        for x in tfs:
            full = os.path.join(d, x)
            try:
                mt = os.path.getmtime(full)
            except Exception:
                continue
            fsc = score_tech_name(os.path.splitext(x)[0], file_want) * 0.5 + score_tech_name(os.path.splitext(x)[0], [file_want[0]])
            cands.append((dsc + fsc, full, mt))
    return _rank(cands)

def find_laker_pdk():
    f, want = _laker_want()
    base = _ci_child(CLIB_ROOT, f) or ""
    if not base:
        return []
    cands = []
    for d in _subdirs_upto(base, 4):
        if os.path.basename(d).lower() != 'pdk':
            continue
        rel = os.path.dirname(os.path.relpath(d, base))
        sc = score_tech_name(rel or "-", want)
        target = d.rstrip('/') + '/'
        hits = collect_files([d], lambda n: n == "cds.lib", max_depth=3, limit=1)
        if hits:
            sc += 10
            target = hits[0]
        cands.append((sc, target, os.path.getmtime(d)))
    return _rank(cands)

def find_laker_udd():
    f, want = _laker_want()
    base = os.path.join(CLIB_ROOT, "UDD")
    want_f = [('f', f, 30)] + want
    cands = []
    for d in _subdirs_upto(base, 1):
        cands.append((score_tech_name(os.path.basename(d), want_f), d.rstrip('/') + '/', os.path.getmtime(d)))
    return _rank(cands)

def compute_laker_paths():
    res = {}
    for key, fn in (("dr", find_laker_dr), ("tf", find_laker_tf), ("pdk", find_laker_pdk), ("udd", find_laker_udd)):
        try:
            res[key] = fn()
        except Exception as e:
            log("> Laker %s search error: %s" % (key.upper(), safe_unicode(e)))
            res[key] = []
    return res

def _laker_template_paths():
    f_val, p_val, t_val, c_val = var_f.get(), var_p.get(), var_t.get(), var_c.get()
    return {
        "dr": os.path.join(DR_ROOT, f_val, p_val + "_" + (t_val.upper() + "_" if t_val else "") + c_val.upper(), "DR") + "/",
        "tf": os.path.join(TF_ROOT, f_val, p_val + "_" + c_val) + "/",
        "pdk": os.path.join(CLIB_ROOT, f_val, p_val, t_val, c_val, "PDK") + "/",
        "udd": os.path.join(CLIB_ROOT, "UDD") + "/",
    }

def _laker_auto_set(var, key, value, force):
    """Like auto_set for Laker fields: keep a value the user typed unless the
    foundry conditions changed (force)."""
    cur = var.get().strip()
    last = _auto_values.get(key)
    user_owned = bool(cur) and cur != last and os.path.exists(resolve_path(cur))
    if user_owned and not force:
        return False
    if cur != value:
        var.set(value)
    _auto_values[key] = value
    return True

def apply_laker_paths(res, force):
    tmpl = _laker_template_paths()
    for key, var, label in (("dr", var_laker_dr, "DR"), ("tf", var_laker_tf, "TF"), ("pdk", var_laker_pdk, "PDK"), ("udd", var_laker_udd, "UDD")):
        ranked = res.get(key) or []
        _laker_cands[key] = ranked
        good = [c for c in ranked if c[0] > 0]
        value = good[0][1] if good else tmpl[key]
        if _laker_auto_set(var, "laker_" + key, value, force) and good:
            extra = ("  (next: %s, score %.0f)" % (good[1][1], good[1][0])) if len(good) > 1 else ""
            log("> Laker %s: %s  [score %.0f]%s" % (label, value, good[0][0], extra))
    check_laker_all_statuses()

_laker_scan_token = [0]
_laker_force_pending = [False]

def update_laker_paths(proj_changed=False):
    global _in_laker_update
    if mode_var.get() != "laker" or _in_laker_update:
        return
    if lock_laker_var.get() == 1:
        check_laker_all_statuses()
        return
    _in_laker_update = True
    try:
        p_name = project_var.get().strip()
        u_name = get_current_username()
        rd_val = rd_name_var.get().strip()
        if p_name:
            _laker_auto_set(var_laker_lib, "laker_lib", home_path(u_name, p_name, "lib") + "/", proj_changed)
            if proj_changed or not var_laker_work_dir.get().strip():
                var_laker_work_dir.set(home_path(u_name, p_name) + "/")
            if proj_changed or not var_laker_copy_dst.get().strip():
                var_laker_copy_dst.set(home_path(u_name, p_name, "sch") + "/")
            if proj_changed or not var_laker_copy_src.get().strip():
                if rd_val and rd_val.upper() != "ALL":
                    var_laker_copy_src.set(home_path(p_name, "FROM_DESIGN", rd_val) + "/")
                else:
                    var_laker_copy_src.set(home_path(p_name, "FROM_DESIGN") + "/")
    finally:
        _in_laker_update = False
    inputs = (var_f.get(), var_p.get(), var_t.get(), var_c.get(), var_m.get())
    # A condition change stays "forced" even if a newer refresh supersedes it.
    force = inputs != _laker_last_inputs[0] or _laker_force_pending[0]
    _laker_force_pending[0] = force
    _laker_last_inputs[0] = inputs
    _laker_scan_token[0] += 1
    tok = _laker_scan_token[0]
    def done(res):
        if tok == _laker_scan_token[0]:
            busy_end("laker")
            if res is not None:
                _laker_force_pending[0] = False
                apply_laker_paths(res, force)
            else:
                check_laker_all_statuses()
    check_laker_all_statuses()
    busy_begin("laker", "DR / TF / PDK", (lbl_dr_status, lbl_tf_status, lbl_pdk_status, lbl_udd_status))
    run_in_background(capture_ui_snapshot(), compute_laker_paths, done)

def pick_laker_candidate(key, var, title):
    ranked = _laker_cands.get(key) or []
    if not ranked:
        log("> No %s candidates found (check F/P/T/C/M settings)." % key.upper())
        return
    items = ["%5.0f   %s" % (c[0], c[1]) for c in ranked[:60]]
    def on_pick(item):
        val = item.split(None, 1)[1].strip() if item else ""
        if val:
            var.set(val)
            _auto_values.pop("laker_" + key, None)
    open_list_picker(title + "  (score: higher = better match)", items, on_pick, geometry="760x420")

def check_laker_all_statuses():
    check_path_status(var_laker_dr.get(), lbl_dr_status)
    check_path_status(var_laker_lib.get(), lbl_lib_status)
    check_tf_file_status(var_laker_tf.get(), lbl_tf_status)
    check_path_status(var_laker_udd.get(), lbl_udd_status)
    check_path_status(var_laker_pdk.get(), lbl_pdk_status)
    check_path_status(var_laker_work_dir.get(), lbl_work_dir_status)
    check_path_status(var_laker_copy_src.get(), lbl_copy_src_status)
    check_path_status(var_laker_copy_dst.get(), lbl_copy_dst_status)
    update_create_dirs_button_state()

def update_laker_copy_button_style(*args):
    src = resolve_path(var_laker_copy_src.get().strip())
    if not src or not os.path.exists(src):
        btn_exec_copy.config(text="Copy / Extract File", bg="#7F8C8D")
    elif os.path.isdir(src):
        btn_exec_copy.config(text="Copy Folder", bg="#2980B9")
    elif src.lower().endswith(('.tar', '.tar.gz', '.tgz', '.tar.bz2')):
        btn_exec_copy.config(text="Copy & Extract Tar", bg="#E67E22")
    else:
        btn_exec_copy.config(text="Copy File", bg="#8E44AD")

def get_personal_project_subdir(subdir_name):
    user_name = get_current_username()
    proj_name = project_var.get().strip()
    if not user_name or not proj_name:
        return ""
    return home_path(user_name, proj_name, subdir_name.strip("/")) + "/"

def confirm_laker_command(target_dir, default_command, title_text):
    target_dir = resolve_path(target_dir)
    if target_dir and os.path.isfile(target_dir):
        target_dir = os.path.dirname(target_dir)
    if not target_dir or not os.path.isdir(target_dir):
        mb.showwarning("Warning", "Directory not found:\n" + safe_unicode(target_dir or "-"))
        return
    top = tk.Toplevel(w)
    top.title(title_text)
    top.geometry("620x180")
    top.transient(w)
    tk.Label(top, text="Working Directory:", font=("Helvetica", 9, "bold"), image=get_icon("folder", "#2C3E50") or "", compound='left').pack(anchor='w', padx=10, pady=(10, 2))
    tk.Label(top, text=target_dir, fg="#555555", anchor='w').pack(fill='x', padx=10)
    tk.Label(top, text="Command (Editable):", font=("Helvetica", 9, "bold"), image=get_icon("terminal", "#2C3E50") or "", compound='left').pack(anchor='w', padx=10, pady=(8, 2))
    cmd_var = tk.StringVar(value=default_command)
    ent = tk.Entry(top, textvariable=cmd_var, font=("Courier", 10))
    ent.pack(fill='x', padx=10)
    ent.focus_set()
    def execute_now():
        cmd_text = cmd_var.get().strip()
        if not cmd_text:
            mb.showwarning("Warning", "Command cannot be empty!", parent=top)
            return
        top.destroy()
        try:
            sp.Popen(cmd_text, cwd=target_dir, shell=True)
            log("> Executed in %s: %s" % (target_dir, cmd_text))
        except Exception as exc:
            log("> Command execution error: " + safe_unicode(exc))
    def terminal_only():
        top.destroy()
        open_terminal_at(target_dir)
    f_btn = tk.Frame(top)
    f_btn.pack(fill='x', padx=10, pady=12)
    tk.Button(f_btn, text="Run Command", command=execute_now, bg="#27AE60", fg="#FFFFFF", font=("Helvetica", 9, "bold")).pack(side='left', padx=2)
    tk.Button(f_btn, text="Terminal Only", command=terminal_only, bg="#34495E", fg="#FFFFFF", font=("Helvetica", 9, "bold")).pack(side='left', padx=2)
    tk.Button(f_btn, text="Cancel", command=top.destroy).pack(side='right', padx=2)
    ent.bind('<Return>', lambda event: execute_now())
    top.bind('<Escape>', lambda event: top.destroy())

def _dir_for_open(path_str):
    p = resolve_path(path_str)
    if " " in p and not os.path.exists(p):
        for pt in p.split():
            if pt.startswith("/"):
                p = pt
                break
    p_dir = p if os.path.isdir(p) else os.path.dirname(p)
    while p_dir and not os.path.isdir(p_dir) and p_dir != os.path.dirname(p_dir):
        p_dir = os.path.dirname(p_dir)
    if not p_dir or not os.path.isdir(p_dir):
        p_dir = os.getcwd()
    return p_dir

def _shell_quote(s):
    return "'" + safe_unicode(s).replace("'", "'\\''") + "'"

def open_terminal_at(path_str):
    p_dir = _dir_for_open(path_str)
    for term_cmd in ("gnome-terminal --tab --working-directory=%s", "konsole --workdir %s", "xterm -e 'cd %s && $SHELL'"):
        exe = term_cmd.split()[0]
        if any([os.access(os.path.join(d, exe), os.X_OK) for d in os.environ.get("PATH", "").split(":") if d]):
            try:
                if exe == "xterm":
                    sp.Popen(["xterm"], cwd=p_dir)
                else:
                    sp.Popen(term_cmd % _shell_quote(p_dir) + " &", shell=True)
                log("> Terminal: " + p_dir)
                return
            except Exception as e:
                log("> Open Terminal error: " + safe_unicode(e))
    log("> No terminal program found (gnome-terminal/konsole/xterm).")

def open_konqueror_at(path_str):
    p_dir = _dir_for_open(path_str)
    try:
        sp.Popen("konqueror " + _shell_quote(p_dir) + " &", shell=True)
    except Exception as e:
        log("> Open Konqueror error: " + safe_unicode(e))

def show_dir_status(target_sub):
    proj = project_var.get().strip()
    if not proj:
        mb.showwarning("Warning", "Project is not set!")
        return
    target_dir = home_path(get_current_username(), proj, target_sub)
    if not os.path.isdir(target_dir):
        mb.showinfo(target_sub + " Status", "Directory not found:\n" + target_dir)
        return
    files = sorted(list_dir_safe(target_dir))
    top = tk.Toplevel(w)
    top.title(target_sub + " Status")
    top.geometry("420x300")
    top.bind("<Escape>", lambda e: top.destroy())
    txt = tk.Text(top, font=("Courier", 10))
    txt.pack(fill='both', expand=True)
    lines = []
    for f in files:
        fp = os.path.join(target_dir, f)
        tag = "@" if os.path.islink(fp) else ("/" if os.path.isdir(fp) else " ")
        lines.append(tag + " " + f)
    txt.insert('1.0', "Path: " + target_dir + "\n\n" + ("\n".join(lines) if lines else "(Empty)"))
    txt.config(state='disabled')

def execute_laker_action(entry_var, action_type, forced_sub=None):
    proj = project_var.get().strip()
    val = resolve_path(entry_var.get().strip())
    if not proj:
        mb.showwarning("Warning", "Project is not set!")
        return
    if not val or not os.path.exists(val):
        mb.showwarning("Warning", "Source path not found:\n" + safe_unicode(val or "-"))
        return
    target_sub = forced_sub or ("pdk" if ("pdk" in val.lower() or "cds.lib" in val.lower()) else ("lib" if "lib" in val.lower() else "tf"))
    target_dir = home_path(get_current_username(), proj, target_sub) + "/"
    if not os.path.isdir(target_dir):
        mb.showwarning("Warning", "Target directory not found:\n" + target_dir + "\n\nUse 'Create Folders' first.")
        return
    if os.path.isdir(val) and not val.endswith("/"):
        val += "/"
    if os.path.isdir(val):
        val_target = val + ("*.tf" if (action_type == "ln" and target_sub == "tf") else "*")
    else:
        val_target = _shell_quote(val)
    cmd_type = "cp -pa" if action_type == "cp" else "ln -sf"
    cmd_str = "cd " + _shell_quote(target_dir) + " && " + cmd_type + " " + val_target + " ."
    if mb.askyesno("Confirm Execution", "Target:\n" + target_dir + "\n\nCmd:\n" + cmd_str + "\n\nExecute?"):
        try:
            proc = sp.Popen(cmd_str, shell=True, stdout=sp.PIPE, stderr=sp.STDOUT)
            out = safe_unicode(proc.communicate()[0]).strip()
            log("> Executed: " + cmd_str + ("" if proc.returncode == 0 else ("  [rc=%d] %s" % (proc.returncode, out))))
        except Exception as e:
            log("> Execution error: " + safe_unicode(e))
        check_laker_all_statuses()

def update_create_dirs_button_state():
    try:
        btn = btn_create_dirs
    except NameError:
        return
    base_dir = resolve_path(var_laker_work_dir.get().strip())
    subdirs = [s.strip("/") for s in var_laker_subdirs.get().split() if s.strip("/")]
    tip = getattr(btn, "_tooltip", None)
    def set_tip(text):
        if tip is not None:
            tip.text = text
    if not base_dir:
        btn.config(state="disabled", text="Path Not Set", bg="#BDC3C7")
        set_tip("請先設定工作目錄路徑")
    elif not os.path.exists(base_dir):
        btn.config(state="normal", text="Create Project & Folders", bg="#27AE60", fg="#FFFFFF")
        set_tip("專案目錄不存在，將建立專案主目錄及所有子資料夾")
    elif not subdirs:
        btn.config(state="disabled", text="No Folders to Create", bg="#BDC3C7")
        set_tip("專案目錄已存在，且未指定子資料夾")
    else:
        missing = [s for s in subdirs if not os.path.exists(os.path.join(base_dir, s))]
        if missing:
            btn.config(state="normal", text="Create Missing Folders", bg="#27AE60", fg="#FFFFFF")
            set_tip("將建立缺少的子資料夾: " + ", ".join(missing))
        else:
            btn.config(state="disabled", text="Folders Complete", bg="#BDC3C7", fg="#7F8C8D")
            set_tip("所有指定的資料夾均已存在")
    recolor_button_icon(btn)

def create_laker_personal_dirs():
    base_dir = resolve_path(var_laker_work_dir.get().strip())
    if not base_dir:
        mb.showwarning("Error", "Base work directory path cannot be empty!")
        return
    if not os.path.exists(base_dir):
        try:
            os.makedirs(base_dir)
            log("> Created base directory: " + base_dir)
        except Exception as e:
            mb.showerror("Permission Error", "Cannot create base directory:\n" + safe_unicode(e))
            return
    created = []
    errs = []
    for s in var_laker_subdirs.get().split():
        s_clean = s.strip("/")
        if not s_clean:
            continue
        target = os.path.join(base_dir, s_clean)
        if os.path.exists(target):
            created.append(s_clean + " (exists)")
            continue
        try:
            os.makedirs(target)
            created.append(s_clean)
        except Exception as e:
            errs.append(s_clean + " (" + safe_unicode(e) + ")")
    msg = "Work Directories Processed:\nBase: " + base_dir + "\n"
    if created:
        msg += "\nSuccess/Existing:\n" + "\n".join(created)
    if errs:
        msg += "\n\nErrors:\n" + "\n".join(errs)
        mb.showerror("Directory Creation Warning", msg)
    else:
        mb.showinfo("Success", msg)
    log("> Personal directories created/verified.")
    check_laker_all_statuses()

def _safe_tar_members(tar, dest):
    dest_abs = os.path.abspath(dest)
    for member in tar.getmembers():
        target = os.path.abspath(os.path.join(dest_abs, member.name))
        if not (target == dest_abs or target.startswith(dest_abs + os.sep)):
            raise IOError("Unsafe path in archive: " + member.name)
        yield member

def do_laker_file_copy():
    src = resolve_path(var_laker_copy_src.get().strip())
    dst = resolve_path(var_laker_copy_dst.get().strip())
    if not src or not os.path.exists(src):
        mb.showerror("Copy Error", "Source path does not exist:\n" + src)
        return
    if not dst:
        mb.showerror("Copy Error", "Destination path cannot be empty!")
        return
    if not os.path.exists(dst):
        try:
            os.makedirs(dst)
        except Exception as e:
            mb.showerror("Permission Denied", "Cannot create destination directory:\n" + safe_unicode(e))
            return
    if not os.access(dst, os.W_OK):
        mb.showerror("Permission Denied", "You do not have write permission for destination:\n" + dst)
        return
    item_name = os.path.basename(src.rstrip("/\\"))
    target_path = os.path.join(dst, item_name)
    try:
        if os.path.isdir(src):
            if os.path.exists(target_path):
                if not mb.askyesno("Overwrite Warning", "Target directory already exists:\n" + target_path + "\n\nOverwrite contents?"):
                    return
                for item in list_dir_safe(src):
                    if item.startswith('.'):
                        continue
                    s_item = os.path.join(src, item)
                    d_item = os.path.join(target_path, item)
                    if os.path.isdir(s_item):
                        if os.path.exists(d_item):
                            shutil.rmtree(d_item)
                        shutil.copytree(s_item, d_item, symlinks=True)
                    else:
                        shutil.copy2(s_item, d_item)
            else:
                shutil.copytree(src, target_path, symlinks=True)
            log("> Copied directory from " + src + " to " + target_path)
            mb.showinfo("Copy Complete", "Successfully copied directory to:\n" + target_path)
        else:
            if os.path.exists(target_path) and not mb.askyesno("Overwrite Warning", "Target file already exists:\n" + target_path + "\n\nOverwrite?"):
                return
            shutil.copy2(src, target_path)
            log("> Copied file to " + target_path)
            if target_path.lower().endswith(('.tar', '.tar.gz', '.tgz', '.tar.bz2')):
                try:
                    tar = tarfile.open(target_path)
                    try:
                        tar.extractall(path=dst, members=_safe_tar_members(tar, dst))
                    finally:
                        tar.close()
                    log("> Extracted archive into " + dst)
                    mb.showinfo("Copy & Extract Complete", "Successfully copied and extracted:\n" + item_name + "\nInto: " + dst)
                except Exception as tar_err:
                    mb.showerror("Extract Error", "Copied file, but failed to extract archive:\n" + safe_unicode(tar_err))
            else:
                mb.showinfo("Copy Complete", "Successfully copied file to:\n" + target_path)
    except Exception as err:
        mb.showerror("Copy / Permission Error", "Error copying file/directory:\n" + safe_unicode(err))
        log("> Copy error: " + safe_unicode(err))
    check_laker_all_statuses()

_md5_cache = {}
_md5_lock = threading.Lock()

def _md5_of(filepath):
    """Full md5 hex, cached by (path, mtime, size). Thread-safe."""
    if not filepath or not os.path.isfile(filepath):
        return "-"
    sig = _file_sig(filepath)
    key = (filepath, sig)
    _md5_lock.acquire()
    try:
        if key in _md5_cache:
            return _md5_cache[key]
    finally:
        _md5_lock.release()
    try:
        h = hashlib.md5()
        f = open(filepath, 'rb')
        try:
            while True:
                chunk = f.read(4 * 1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
        finally:
            f.close()
        res = h.hexdigest()
    except Exception:
        return "Err"
    _md5_lock.acquire()
    try:
        _md5_cache[key] = res
    finally:
        _md5_lock.release()
    return res

def get_file_md5_last6(filepath, force_calc=False):
    full = _md5_of(filepath)
    return full[-6:] if full not in ("-", "Err") else full

def get_file_md5_full(filepath):
    return _md5_of(filepath)

def parse_time_correction(value=None):
    """Seconds to add to the LOCAL clock to get the verification-server clock."""
    if value is None and globals().get("_auto_time_initialized", False):
        return int(round(globals().get("_auto_time_correction_seconds", 0)))
    if value is None:
        try:
            value = ui_val("vm_time_correction_var") or "+00:00:00"
        except Exception:
            value = "+00:00:00"
    match = re.match(r'^([+-]?)(\d+):(\d{1,2}):(\d{1,2})$', safe_unicode(value or "").strip())
    if not match:
        return 0
    sign = -1 if match.group(1) == '-' else 1
    minutes = int(match.group(3))
    seconds = int(match.group(4))
    if minutes > 59 or seconds > 59:
        return 0
    return sign * (int(match.group(2)) * 3600 + minutes * 60 + seconds)

def format_time_correction(seconds):
    try:
        total = int(round(float(seconds)))
    except Exception:
        total = 0
    sign = '+' if total >= 0 else '-'
    total = abs(total)
    return "%s%02d:%02d:%02d" % (sign, total // 3600, (total % 3600) // 60, total % 60)

def server_now():
    """Local clock converted to verification-server time."""
    return time.time() + parse_time_correction()

def get_corrected_local_epoch(epoch=None):
    return (time.time() if epoch is None else float(epoch)) + parse_time_correction()

def get_corrected_run_elapsed(run_start_epoch):
    """RUN elapsed = server-now - dvgui_run.cfg mtime (both server clock)."""
    try:
        return max(0, server_now() - float(run_start_epoch))
    except Exception:
        return 0

def format_file_time(filepath, with_year=True, apply_correction=False):
    # File mtimes are compared with other file mtimes (same server clock);
    # apply_correction is kept for API compatibility and intentionally ignored.
    if not filepath or not os.path.exists(filepath):
        return "-"
    try:
        fmt = "%Y-%m-%d %H:%M:%S" if with_year else "%m-%d %H:%M:%S"
        return datetime.datetime.fromtimestamp(os.path.getmtime(filepath)).strftime(fmt)
    except Exception:
        return "-"

def format_seconds_diff(seconds):
    try:
        seconds = abs(float(seconds))
    except Exception:
        seconds = 0
    if seconds < 60:
        return str(int(seconds)) + "s"
    elif seconds < 3600:
        return str(int(seconds // 60)) + "m"
    elif seconds < 86400:
        return str(int(seconds // 3600)) + "h " + str(int((seconds % 3600) // 60)) + "m"
    return str(int(seconds // 86400)) + "d " + str(int((seconds % 86400) // 3600)) + "h"

def _default_waive_cat(cat_l):
    return {"waived_rules": [], "keywords": [] if cat_l == "jump" else ["density", "lambda", "ascii"]}

def load_waived_rules_json(category=None, json_path=None):
    target = json_path or DEFAULT_WAIVED_JSON
    default_all = {"drc": _default_waive_cat("drc"), "aerc": _default_waive_cat("aerc"), "jump": _default_waive_cat("jump")}
    data = None
    if json and os.path.isfile(target):
        try:
            data = json.loads(read_text(target, use_cache=False) or "{}")
        except Exception:
            data = None
    if not isinstance(data, dict):
        data = default_all
    if "waived_rules" in data or "keywords" in data:
        data = {
            "drc": {"waived_rules": data.get("waived_rules", []), "keywords": data.get("keywords", ["density", "lambda", "ascii"])},
            "aerc": _default_waive_cat("aerc"), "jump": _default_waive_cat("jump")
        }
    if category:
        cat_l = category.lower()
        cat = data.get(cat_l)
        if not isinstance(cat, dict):
            cat = _default_waive_cat(cat_l)
        cat.setdefault("waived_rules", [])
        cat.setdefault("keywords", [])
        return cat
    return data

def save_waived_rules_json(data, category=None, json_path=None):
    target = json_path or DEFAULT_WAIVED_JSON
    if not json:
        return False
    try:
        if category:
            full_data = load_waived_rules_json(category=None, json_path=target)
            full_data[category.lower()] = data
            out_data = full_data
        else:
            out_data = data
        f = open(target, 'w')
        try:
            json.dump(out_data, f, indent=4)
        finally:
            f.close()
        return True
    except Exception as e:
        log("> Save waived JSON error: " + safe_unicode(e))
        return False

# ---------------------------------------------------------------------------
# Calibre ASCII results database parser.
# Format: line 1 = "<TOPCELL> <precision>"; then per check:
#   <rule name>
#   <current_count> <original_count> <n_text_lines> [date ...]
#   <n_text_lines lines of rule text>
#   result records: "p <n> <vertices>" / "e <n> <...>" + coordinate lines,
#   optional property lines.
# ---------------------------------------------------------------------------
_drc_db_cache = {}
_RESULT_HDR = re.compile(r'^[pe]\s+\d+\s+\d+')
_NUM_LINE = re.compile(r'^[\s\-0-9.eE+]+$')

def parse_calibre_drc_db(db_path):
    if not db_path or not os.path.isfile(db_path):
        return []
    sig = _file_sig(db_path)
    hit = _drc_db_cache.get(db_path)
    if hit and hit[0] == sig:
        return [dict(r) for r in hit[1]]
    rules = []
    try:
        lines = read_text(db_path, use_cache=False).splitlines()
        n = len(lines)
        i = 1 if n and len(lines[0].split()) <= 2 else 0
        while i < n:
            name = lines[i].strip()
            i += 1
            if not name or _NUM_LINE.match(name) or _RESULT_HDR.match(name):
                continue
            if i >= n:
                break
            hdr = lines[i].split()
            if len(hdr) < 3 or not (hdr[0].isdigit() and hdr[1].isdigit() and hdr[2].isdigit()):
                # Not a check header; treat as stray line and continue.
                continue
            i += 1
            count = int(hdr[0])
            n_txt = int(hdr[2])
            desc = []
            for k in range(n_txt):
                if i + k < n:
                    t = lines[i + k].strip()
                    if t and not t.lower().startswith("rule file"):
                        desc.append(t)
            i += n_txt
            # Skip result geometry / property lines until the next check name.
            while i < n:
                s = lines[i]
                ss = s.strip()
                if not ss or _RESULT_HDR.match(ss) or _NUM_LINE.match(s) or s[:1] in (' ', '\t') or ss[:2] in ('p ', 'e ', 'c ', 'P ', 'E ', 'C '):
                    i += 1
                    continue
                # Lookahead: a real check name is followed by a numeric header.
                if i + 1 < n:
                    nh = lines[i + 1].split()
                    if len(nh) >= 3 and nh[0].isdigit() and nh[1].isdigit() and nh[2].isdigit():
                        break
                i += 1
            rules.append({"rule": name, "count": count, "desc": " | ".join(desc)})
    except Exception as e:
        log("> DB parse error (%s): %s" % (db_path, safe_unicode(e)))
        return []
    _drc_db_cache[db_path] = (sig, rules)
    return [dict(r) for r in rules]

def parse_drc_summary_total(folder_path):
    """Return TOTAL DRC Results Generated from a summary file, or None."""
    cands = [os.path.join(folder_path, f) for f in list_dir_safe(folder_path) if f.lower().endswith(('.summary', '.sum'))]
    for c in sorted(cands, key=lambda x: -os.path.getmtime(x)):
        m = re.search(r'TOTAL\s+DRC\s+Results\s+Generated\s*:\s*(\d+)', read_text(c, max_bytes=2000000, tail=True), re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None

_softchk_cache = {}

def parse_softchk_file(softchk_path):
    if not softchk_path or not os.path.isfile(softchk_path):
        return []
    sig = _file_sig(softchk_path)
    hit = _softchk_cache.get(softchk_path)
    if hit and hit[0] == sig:
        return [dict(r) for r in hit[1]]
    rule_counts = {}
    rule_descs = {}
    for line in read_lines(softchk_path):
        ls = line.strip()
        if not ls or ls.startswith('#') or ls.startswith('//'):
            continue
        parts = ls.split()
        rule_name = parts[0]
        rule_counts[rule_name] = rule_counts.get(rule_name, 0) + 1
        if rule_name not in rule_descs:
            rule_descs[rule_name] = " ".join(parts[1:]) if len(parts) > 1 else "Softchk Violation"
    items = [{"rule": r, "count": rule_counts[r], "desc": rule_descs[r]} for r in sorted(rule_counts.keys())]
    _softchk_cache[softchk_path] = (sig, items)
    return [dict(r) for r in items]

def is_rule_waived(rule_name, desc_text, waived_cfg):
    r_name = safe_unicode(rule_name).strip()
    d_lower = safe_unicode(desc_text).lower()
    if r_name.upper() in set([safe_unicode(x).strip().upper() for x in waived_cfg.get("waived_rules", [])]):
        return True
    for kw in waived_cfg.get("keywords", []):
        kw_l = safe_unicode(kw).strip().lower()
        if kw_l and (kw_l in r_name.lower() or kw_l in d_lower):
            return True
    return False

_dvgui_launch_epochs = {}

def _find_target_log(folder_path, cat_l):
    # Category-specific log names first so e.g. ant/ never picks a copied drc.log.
    names = []
    if cat_l:
        names += [cat_l + ".log", "calibre_" + cat_l + ".log"]
    if cat_l == "lvs":
        names += ["calibre_lvs.log", "lvs.log", "drc.log", "calibre_drc.log"]
    else:
        names += ["drc.log", "calibre_drc.log", "lvs.log", "calibre_lvs.log"]
    names += ["jump.log", "ant.log", "antenna.log", "calibre.log", "run.log"]
    for nm in names:
        c = os.path.join(folder_path, nm)
        if os.path.isfile(c):
            return c
    log_files = []
    for f in list_dir_safe(folder_path):
        full_p = os.path.join(folder_path, f)
        if f.lower().endswith(".log") and not f.startswith('.') and os.path.isfile(full_p):
            try:
                log_files.append((os.path.getmtime(full_p), full_p))
            except Exception:
                pass
    if log_files:
        log_files.sort(reverse=True)
        return log_files[0][1]
    return ""

_PAT_COMP = re.compile(r'---\s*CALIBRE.*?COMPLETED\s*-\s*([A-Za-z]{3}\s+[A-Za-z]{3}\s+\d+\s+\d+:\d+:\d+\s+\d{4})', re.IGNORECASE)
_PAT_COMP_ALT = re.compile(r'---\s*CALIBRE.*?COMPLETED\s*-\s*(.+)', re.IGNORECASE)
_PAT_ERROR_LINE = re.compile(r'(^|\W)(ERROR|FATAL)(\W|$)')

def get_calibre_log_info(folder_path, category=""):
    if not folder_path or not os.path.isdir(folder_path):
        return "MISS", "miss", "miss", 0, ""
    cat_l = (category or "").lower().strip() or os.path.basename(folder_path.rstrip('/\\')).lower()
    target_log = _find_target_log(folder_path, cat_l)
    if not target_log:
        return "MISS", "miss", "miss", 0, ""
    is_completed = False
    is_error_last = False
    completed_time_str = ""
    completed_epoch = 0
    lines = read_lines(target_log, max_bytes=500000, tail=True)
    non_empty = [ln.strip() for ln in lines if ln.strip()]
    if non_empty and _PAT_ERROR_LINE.search(non_empty[-1].upper()):
        is_error_last = True
    if cat_l == "lvs":
        check_pat = re.compile(r'---\s*GRAND\s+TOTAL|LVS\s+completed', re.IGNORECASE)
    elif cat_l == "jump":
        check_pat = re.compile(r'---\s*(?:GRAND\s+TOTAL|LVS\s+SOFTCHK)', re.IGNORECASE)
    else:
        check_pat = re.compile(r'---\s*SUMMARY\s+REPORT|TOTAL\s+DRC\s+Results\s+Generated', re.IGNORECASE)
    for line in reversed(lines):
        line_s = line.strip()
        if not is_completed and check_pat.search(line_s):
            is_completed = True
        if not completed_time_str:
            m = _PAT_COMP.search(line_s) or _PAT_COMP_ALT.search(line_s)
            if m:
                norm_ts = re.sub(r'\s+', ' ', m.group(1).strip())
                try:
                    dt = datetime.datetime.strptime(norm_ts, "%a %b %d %H:%M:%S %Y")
                    completed_epoch = time.mktime(dt.timetuple())
                    completed_time_str = dt.strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    completed_time_str = norm_ts
        if is_completed and completed_time_str:
            break
    if completed_time_str and not is_completed:
        is_completed = True
    cfg_file = os.path.join(folder_path, "dvgui_run.cfg")
    run_start_epoch = 0
    if os.path.isfile(cfg_file):
        try:
            run_start_epoch = os.path.getmtime(cfg_file)
        except Exception:
            run_start_epoch = 0
    # Waiting for the newly launched run: compare cfg mtime with the cfg mtime
    # recorded at launch (same server clock; immune to local clock skew).
    launch_rec = _dvgui_launch_epochs.get(os.path.abspath(folder_path))
    cfg_waiting_for_current_run = False
    if launch_rec is not None:
        prev_mtime, launch_local = launch_rec
        if run_start_epoch and run_start_epoch > prev_mtime + 0.5:
            _dvgui_launch_epochs.pop(os.path.abspath(folder_path), None)
        elif time.time() - launch_local < 6 * 3600:
            cfg_waiting_for_current_run = True
        else:
            _dvgui_launch_epochs.pop(os.path.abspath(folder_path), None)
    if not run_start_epoch:
        try:
            run_start_epoch = os.path.getmtime(target_log)
        except Exception:
            run_start_epoch = server_now()
    if cfg_waiting_for_current_run:
        return "RUNNING", "RUN WAIT", "RUNNING (waiting for dvgui to write dvgui_run.cfg)", 0, target_log
    if is_error_last and not (cat_l == "jump" and is_completed):
        return "ABNORMAL", "ERR", "EXECUTION ERROR", 0, target_log
    log_newer_than_cfg = True
    try:
        log_newer_than_cfg = os.path.getmtime(target_log) + 1.0 >= run_start_epoch
    except Exception:
        pass
    if not is_completed or not log_newer_than_cfg:
        elapsed = get_corrected_run_elapsed(run_start_epoch)
        if elapsed < 60:
            elapsed_str = "%ds" % int(elapsed)
        elif elapsed < 3600:
            elapsed_str = "%dm%ds" % (int(elapsed) // 60, int(elapsed) % 60)
        else:
            elapsed_str = "%dh%dm" % (int(elapsed) // 3600, (int(elapsed) % 3600) // 60)
        corr_text = format_time_correction(parse_time_correction())
        return ("RUNNING", "RUN " + elapsed_str,
                "RUNNING (Elapsed: " + elapsed_str + " since dvgui_run.cfg, Time adj: " + corr_text + ")",
                run_start_epoch, target_log)
    if completed_epoch > 0:
        epoch = completed_epoch
        full_str = completed_time_str + " (" + format_seconds_diff(server_now() - epoch) + " ago)"
        short_str = completed_time_str[5:16]
    else:
        try:
            epoch = os.path.getmtime(target_log)
            full_str = format_file_time(target_log) + " (" + format_seconds_diff(server_now() - epoch) + " ago)"
            short_str = format_file_time(target_log, with_year=False)
        except Exception:
            epoch = 0
            full_str = short_str = "COMPLETED"
    return "COMPLETED", short_str, full_str, epoch, target_log

def _newest_file(folder_path, predicate):
    cand = []
    for f in list_dir_safe(folder_path):
        fp = os.path.join(folder_path, f)
        if predicate(f.lower()) and os.path.isfile(fp):
            try:
                cand.append((os.path.getmtime(fp), fp))
            except Exception:
                pass
    cand.sort(reverse=True)
    return cand[0][1] if cand else ""

def find_lvs_report(folder_path, blk_name=""):
    rep = os.path.join(folder_path, "calibre_lvs.rep")
    if os.path.isfile(rep):
        return rep
    return _newest_file(folder_path, lambda f: f.endswith('.lvs.report') or f.endswith('.rep') or f.endswith('.report'))

def find_drc_db(folder_path):
    db = os.path.join(folder_path, "calibre_drc.db")
    if os.path.isfile(db):
        return db
    return _newest_file(folder_path, lambda f: f.endswith('.db') or f.endswith('.results') or f.endswith('.rdb'))

def _rules_result(fn, rules, target_file, waived_cfg):
    if not rules:
        return {"type": fn, "status": "PASS", "summary": "PASS (0)", "file": target_file, "total_errs": 0, "active_errs": 0, "rules": []}
    tot_err = 0
    act_err = 0
    for r in rules:
        r["waived"] = is_rule_waived(r["rule"], r["desc"], waived_cfg)
        tot_err += r["count"]
        if not r["waived"]:
            act_err += r["count"]
    if act_err == 0:
        return {"type": fn, "status": "WAIVED" if tot_err > 0 else "PASS",
                "summary": ("WAIVED (%d)" % tot_err) if tot_err > 0 else "PASS (0)",
                "file": target_file, "total_errs": tot_err, "active_errs": 0, "rules": rules}
    return {"type": fn, "status": "FAIL", "summary": "FAIL (%d / %d)" % (act_err, tot_err), "file": target_file,
            "total_errs": tot_err, "active_errs": act_err, "rules": rules}

def check_folder_verification_result(folder_name, folder_path, category_key=None):
    fn = folder_name.lower().strip('/')
    cat = category_key or fn
    if fn == 'gds':
        return {"type": "gds", "status": "NONE", "summary": "-", "file": "", "total_errs": 0, "active_errs": 0, "rules": []}
    if not folder_path or not os.path.isdir(folder_path):
        return {"type": fn, "status": "NOT_RUN", "summary": "No Folder", "file": "", "total_errs": 0, "active_errs": 0, "rules": []}
    waived_cfg = load_waived_rules_json(cat)
    if fn == 'lvs':
        rep_file = find_lvs_report(folder_path)
        if not rep_file:
            return {"type": "lvs", "status": "NOT_RUN", "summary": "No Report", "file": "", "total_errs": 0, "active_errs": 0, "rules": []}
        res = {"type": "lvs", "file": rep_file, "rules": []}
        content = read_text(rep_file, max_bytes=400000)
        up = content.upper()
        status = "UNKNOWN"
        m_comp = re.search(r'OVERALL\s+COMPARISON\s+RESULTS', content, re.IGNORECASE)
        if m_comp:
            sub_c = up[m_comp.start():m_comp.start() + 4000]
            if re.search(r'#\s*INCORRECT\s*#', sub_c) or "INCORRECT" in sub_c:
                status = "FAIL"
            elif re.search(r'#\s*CORRECT\s*#', sub_c) or "CORRECT" in sub_c:
                status = "PASS"
        if status == "UNKNOWN":
            if re.search(r'OVERALL\s+STATUS\s*:\s*INCORRECT|LVS\s+COMPARE\s+RESULT\s*:\s*MISMATCH|TOTAL\s+NOT\s+MATCHED\s*:\s*[1-9]', up):
                status = "FAIL"
            elif re.search(r'OVERALL\s+STATUS\s*:\s*CORRECT|LVS\s+COMPARE\s+RESULT\s*:\s*MATCH\b|TOTAL\s+NOT\s+MATCHED\s*:\s*0\b', up):
                status = "PASS"
            elif re.search(r'NOT\s+COMPLETED', up):
                status = "ERROR"
            elif "INCORRECT" in up:
                status = "FAIL"
            elif re.search(r'\bCORRECT\b', up):
                status = "PASS"
        summary = {"PASS": "PASS (CORRECT)", "FAIL": "FAIL (INCORRECT)", "ERROR": "NOT COMPLETED", "UNKNOWN": "REPORT FOUND"}[status]
        errs = 1 if status in ("FAIL", "ERROR") else 0
        res.update({"status": status, "summary": summary, "total_errs": errs, "active_errs": errs})
        return res
    if fn == 'jump':
        target_f = _newest_file(folder_path, lambda f: f.endswith('.softchk'))
        if not target_f:
            return {"type": "jump", "status": "NOT_RUN", "summary": "No .softchk", "file": "", "total_errs": 0, "active_errs": 0, "rules": []}
        return _rules_result("jump", parse_softchk_file(target_f), target_f, waived_cfg)
    db_file = find_drc_db(folder_path)
    if not db_file:
        return {"type": fn, "status": "NOT_RUN", "summary": "No calibre_drc.db", "file": "", "total_errs": 0, "active_errs": 0, "rules": []}
    res = _rules_result(fn, parse_calibre_drc_db(db_file), db_file, waived_cfg)
    summary_total = parse_drc_summary_total(folder_path)
    if summary_total is not None and summary_total != res.get("total_errs", 0):
        res["summary_mismatch"] = "DB total %d != summary %d" % (res.get("total_errs", 0), summary_total)
    return res

def open_report_viewer(file_path, title_prefix="Report Viewer", blk_name=""):
    top = tk.Toplevel(w)
    panel_title = title_prefix + ((" - " + blk_name) if blk_name else "")
    base_name = os.path.basename(file_path) if file_path else ""
    top.title(panel_title + ((" (" + base_name + ")") if base_name else ""))
    top.geometry("960x650")
    top.bind("<Escape>", lambda e: top.destroy())
    f_header = tk.Frame(top, bg="#2C3E50", padx=8, pady=5)
    f_header.pack(fill='x')
    tk.Label(f_header, text="Path:", font=("Helvetica", 9, "bold"), fg="#ECF0F1", bg="#2C3E50", image=get_icon("file", "#ECF0F1") or "", compound='left').pack(side='left', padx=(0, 4))
    entry_path = _readonly_entry(f_header, file_path or "", font=("Courier", 9), bg="#FDFEFE")
    entry_path.pack(side='left', fill='x', expand=True, padx=4)
    if file_path and os.path.exists(file_path):
        try:
            ToolTip(entry_path, "【狀態】 檔案存在 (" + format_size_bytes(os.path.getsize(file_path)) + ")\n【時間】 " + format_file_time(file_path) + "\n【位置】 " + safe_unicode(file_path))
        except Exception:
            pass
    def copy_path_action():
        p = file_path or ""
        if p:
            top.clipboard_clear()
            top.clipboard_append(p)
            log("> Copied path: " + p)
    tk.Button(f_header, text="Copy Path", command=copy_path_action, bg="#27AE60", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=6, pady=1).pack(side='right', padx=2)
    tk.Button(f_header, text="T", command=lambda: open_terminal_at(file_path or ""), bg="#34495E", fg="#FFFFFF", padx=2, pady=1).pack(side='right', padx=2)
    f_find = tk.Frame(top, bg="#EAEDED", padx=6, pady=3)
    f_find.pack(fill='x')
    tk.Label(f_find, text="Find:", bg="#EAEDED", image=get_icon("search", "#2C3E50") or "", compound='left').pack(side='left')
    find_var = tk.StringVar()
    ent_find = tk.Entry(f_find, textvariable=find_var, width=30)
    ent_find.pack(side='left', padx=4)
    lbl_find = tk.Label(f_find, text="", bg="#EAEDED", fg="#7F8C8D")
    lbl_find.pack(side='left', padx=4)
    f_text = tk.Frame(top)
    f_text.pack(fill='both', expand=True, padx=4, pady=4)
    sb_y = tk.Scrollbar(f_text, orient='vertical')
    sb_y.pack(side='right', fill='y')
    sb_x = tk.Scrollbar(f_text, orient='horizontal')
    sb_x.pack(side='bottom', fill='x')
    txt = tk.Text(f_text, wrap='none', yscrollcommand=sb_y.set, xscrollcommand=sb_x.set, font=("Courier", 10), bg="#FAFAFA", fg="#17202A")
    txt.pack(side='left', fill='both', expand=True)
    sb_y.config(command=txt.yview)
    sb_x.config(command=txt.xview)
    txt.tag_config("hit", background="#F9E79F")
    txt.tag_config("cur", background="#F39C12")
    txt.tag_config("err", foreground="#C0392B", font=("Courier", 10, "bold"))
    real_f = resolve_path(file_path) if file_path else ""
    if real_f and os.path.isfile(real_f):
        size = os.path.getsize(real_f)
        content = read_text(real_f, max_bytes=8000000, tail=True, use_cache=False)
        if size > 8000000:
            content = "[... file is %s, showing last 8 MB ...]\n" % format_size_bytes(size) + content
        txt.insert('1.0', content)
        start = '1.0'
        for kw in ("ERROR", "INCORRECT", "FATAL"):
            start = '1.0'
            while True:
                pos = txt.search(kw, start, stopindex='end')
                if not pos:
                    break
                txt.tag_add("err", pos, "%s+%dc" % (pos, len(kw)))
                start = "%s+%dc" % (pos, len(kw))
    else:
        txt.insert('1.0', "[Report file not found or not yet generated:\n" + safe_unicode(file_path or "-") + "]")
    txt.config(state='disabled')
    find_state = {"hits": [], "idx": -1}
    def do_find(*args):
        txt.tag_remove("hit", '1.0', 'end')
        txt.tag_remove("cur", '1.0', 'end')
        kw = find_var.get()
        find_state["hits"] = []
        find_state["idx"] = -1
        if not kw:
            lbl_find.config(text="")
            return
        start = '1.0'
        while len(find_state["hits"]) < 5000:
            pos = txt.search(kw, start, stopindex='end', nocase=1)
            if not pos:
                break
            end = "%s+%dc" % (pos, len(kw))
            txt.tag_add("hit", pos, end)
            find_state["hits"].append(pos)
            start = end
        lbl_find.config(text="%d match(es)  [Enter: next]" % len(find_state["hits"]))
    def find_next(event=None):
        hits = find_state["hits"]
        if not hits:
            return "break"
        find_state["idx"] = (find_state["idx"] + 1) % len(hits)
        pos = hits[find_state["idx"]]
        txt.tag_remove("cur", '1.0', 'end')
        txt.tag_add("cur", pos, "%s+%dc" % (pos, len(find_var.get())))
        txt.see(pos)
        lbl_find.config(text="%d / %d" % (find_state["idx"] + 1, len(hits)))
        return "break"
    find_var.trace('w', lambda *a: debounce("rep_find", 250, do_find))
    ent_find.bind("<Return>", find_next)
    tk.Button(f_find, text="Top", command=lambda: txt.see('1.0'), bg="#8E44AD", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=6, pady=0).pack(side='right', padx=2)
    tk.Button(f_find, text="Bottom", command=lambda: txt.see('end'), bg="#8E44AD", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=6, pady=0).pack(side='right', padx=2)
    ent_find.focus_set()
    return top

def open_interactive_rule_viewer(folder_name, file_path, blk_name="", is_jump=False):
    cat_key = "jump" if is_jump else folder_name.lower()
    has_real_file = bool(file_path and os.path.isfile(file_path))
    parsed_rules = (parse_softchk_file(file_path) if is_jump else parse_calibre_drc_db(file_path)) if has_real_file else []
    waived_cfg = load_waived_rules_json(cat_key)
    top = tk.Toplevel(w)
    panel_title = "Jump Softchk Viewer" if is_jump else ("DRC Database Viewer [" + folder_name + "]")
    top.title(panel_title + " - " + (blk_name or "-"))
    top.geometry("920x640")
    f_db_header = tk.Frame(top, bg="#2C3E50", padx=8, pady=5)
    f_db_header.pack(fill='x')
    tk.Label(f_db_header, text="DB Path (RVE):", font=("Helvetica", 9, "bold"), fg="#ECF0F1", bg="#2C3E50", image=get_icon("db", "#ECF0F1") or "", compound='left').pack(side='left', padx=(0, 4))
    entry_db_path = _readonly_entry(f_db_header, file_path or "", font=("Courier", 9), bg="#FDFEFE")
    entry_db_path.pack(side='left', fill='x', expand=True, padx=4)
    if has_real_file:
        ToolTip(entry_db_path, "【狀態】 檔案存在 (" + format_size_bytes(os.path.getsize(file_path)) + ")\n【時間】 " + format_file_time(file_path) + "\n【位置】 " + safe_unicode(file_path))
    else:
        ToolTip(entry_db_path, "【狀態】 尚未產生實體資料庫檔案\n【位置】 " + (safe_unicode(file_path) if file_path else "-"))
    def copy_db_path_action():
        if file_path:
            top.clipboard_clear()
            top.clipboard_append(file_path)
            log("> Copied DB path for RVE: " + file_path)
    btn_copy_db = tk.Button(f_db_header, text="Copy Path", command=copy_db_path_action, bg="#27AE60", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=6, pady=1)
    btn_copy_db.pack(side='right', padx=2)
    ToolTip(btn_copy_db, "複製資料庫完整路徑至剪貼簿 (供貼至 RVE 使用)")
    f_ctrl = tk.Frame(top, bg="#EAEDED", padx=8, pady=6, bd=1, relief="solid")
    f_ctrl.pack(fill='x')
    tk.Label(f_ctrl, text="Filter:", font=("Helvetica", 9, "bold"), bg="#EAEDED", image=get_icon("search", "#2C3E50") or "", compound='left').pack(side='left')
    filter_var = tk.StringVar()
    entry_flt = tk.Entry(f_ctrl, textvariable=filter_var, width=15)
    entry_flt.pack(side='left', padx=3)
    attach_entry_history(entry_flt, filter_var, "rule_filter")
    cb_hide_waived_var = tk.IntVar(value=0)
    tk.Checkbutton(f_ctrl, text="Hide Waived", variable=cb_hide_waived_var, bg="#EAEDED").pack(side='left', padx=6)
    def auto_waive_density():
        cur_rules = [x.upper() for x in waived_cfg["waived_rules"]]
        added_count = 0
        for r in parsed_rules:
            if "density" in r["rule"].lower() or "density" in r["desc"].lower():
                if r["rule"].upper() not in cur_rules:
                    waived_cfg["waived_rules"].append(r["rule"])
                    cur_rules.append(r["rule"].upper())
                    added_count += 1
        save_waived_rules_json(waived_cfg, category=cat_key)
        refresh_rule_list()
        mb.showinfo("Auto Waive", "Automatically waived and saved %d Density rules." % added_count, parent=top)
    if not is_jump:
        tk.Button(f_ctrl, text="Auto Waive Density", command=auto_waive_density, bg="#16A085", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=4, pady=0).pack(side='left', padx=4)
    lbl_stats = tk.Label(f_ctrl, text="", font=("Helvetica", 9, "bold"), bg="#EAEDED", fg="#2C3E50")
    lbl_stats.pack(side='right', padx=4)
    f_body = tk.PanedWindow(top, orient=tk.VERTICAL, sashrelief=tk.RAISED, bd=1)
    f_body.pack(fill='both', expand=True, padx=6, pady=4)
    hdr_text = ("Jump" if is_jump else "DRC Rule") + " Violations (press 'w' to toggle waive, Ctrl/Shift multi-select):"
    f_top_rules = tk.LabelFrame(f_body, text=hdr_text, font=("Helvetica", 9, "bold"))
    sb_list = tk.Scrollbar(f_top_rules, orient='vertical')
    sb_list.pack(side='right', fill='y')
    lb_rules = tk.Listbox(f_top_rules, yscrollcommand=sb_list.set, selectmode='extended', font=("Courier", 10), exportselection=False)
    lb_rules.pack(side='left', fill='both', expand=True)
    sb_list.config(command=lb_rules.yview)
    f_body.add(f_top_rules, minsize=260)
    f_waived_box = tk.LabelFrame(f_body, text="Waived Rules List [" + cat_key + "] (double-click to remove):", font=("Helvetica", 9, "bold"))
    sb_waived = tk.Scrollbar(f_waived_box, orient='vertical')
    sb_waived.pack(side='right', fill='y')
    lb_waived = tk.Listbox(f_waived_box, yscrollcommand=sb_waived.set, selectmode='single', font=("Courier", 10), fg="#2980B9", exportselection=False)
    lb_waived.pack(side='left', fill='both', expand=True)
    sb_waived.config(command=lb_waived.yview)
    f_body.add(f_waived_box, minsize=140)
    displayed_items = []
    def refresh_rule_list(*args):
        del displayed_items[:]
        lb_rules.delete(0, 'end')
        lb_waived.delete(0, 'end')
        kw = filter_var.get().strip().lower()
        tot_err = 0
        act_err = 0
        waived_err = 0
        for r in parsed_rules:
            r["waived"] = is_rule_waived(r["rule"], r["desc"], waived_cfg)
            tot_err += r["count"]
            if r["waived"]:
                waived_err += r["count"]
            else:
                act_err += r["count"]
            if cb_hide_waived_var.get() == 1 and r["waived"]:
                continue
            if kw and kw not in r["rule"].lower() and kw not in r["desc"].lower():
                continue
            displayed_items.append(r)
        displayed_items.sort(key=lambda x: (x["waived"], -x["count"], x["rule"].lower()))
        if not has_real_file:
            lbl_stats.config(text="[DB file not found yet - showing Waived rules config]", fg="#E67E22")
        else:
            lbl_stats.config(text="Total: %d rules (%d errs) | Active: %d | Waived: %d" % (len(parsed_rules), tot_err, act_err, waived_err), fg="#C0392B" if act_err else "#1E8449")
        for idx, item in enumerate(displayed_items):
            tag = "[WAIVED]" if item["waived"] else "[ACTIVE]"
            lb_rules.insert('end', "%-8s %-24s Count: %-5d %s" % (tag, item["rule"], item["count"], item["desc"]))
            lb_rules.itemconfig(idx, {'fg': '#2980B9' if item["waived"] else '#C0392B'})
        for wr in waived_cfg.get("waived_rules", []):
            lb_waived.insert('end', "[RULE] " + wr)
        for kw_item in waived_cfg.get("keywords", []):
            lb_waived.insert('end', "[KEYWORD] *" + kw_item + "*")
    filter_var.trace('w', refresh_rule_list)
    cb_hide_waived_var.trace('w', refresh_rule_list)
    def toggle_waive_selected(event=None):
        if event is not None and getattr(event, 'widget', None) in (entry_flt,):
            return
        sels = lb_rules.curselection()
        if not sels:
            mb.showwarning("Notice", "Please select a rule in the list first.", parent=top)
            return "break"
        first_sel_idx = int(sels[0])
        selected_rules = [displayed_items[int(s)]["rule"] for s in sels if int(s) < len(displayed_items)]
        w_list = [x.upper() for x in waived_cfg["waived_rules"]]
        for r_name in selected_rules:
            r_upper = r_name.upper()
            if r_upper in w_list:
                waived_cfg["waived_rules"] = [x for x in waived_cfg["waived_rules"] if x.upper() != r_upper]
                w_list = [x for x in w_list if x != r_upper]
            else:
                waived_cfg["waived_rules"].append(r_name)
                w_list.append(r_upper)
        save_waived_rules_json(waived_cfg, category=cat_key)
        refresh_rule_list()
        if displayed_items:
            target_idx = max(0, min(first_sel_idx, len(displayed_items) - 1))
            lb_rules.selection_clear(0, 'end')
            lb_rules.selection_set(target_idx)
            lb_rules.activate(target_idx)
            lb_rules.see(target_idx)
            lb_rules.focus_set()
        return "break"
    def remove_selected_waived(event=None):
        w_sel = lb_waived.curselection()
        if not w_sel:
            return
        w_idx = int(w_sel[0])
        w_text = lb_waived.get(w_idx)
        if w_text.startswith("[RULE] "):
            rule_name = w_text[7:].strip().upper()
            waived_cfg["waived_rules"] = [x for x in waived_cfg["waived_rules"] if x.upper() != rule_name]
        elif w_text.startswith("[KEYWORD] "):
            kw_name = w_text[10:].strip("*").strip().lower()
            waived_cfg["keywords"] = [k for k in waived_cfg["keywords"] if k.lower() != kw_name]
        save_waived_rules_json(waived_cfg, category=cat_key)
        refresh_rule_list()
        if lb_waived.size() > 0:
            next_idx = min(w_idx, lb_waived.size() - 1)
            lb_waived.selection_set(next_idx)
            lb_waived.see(next_idx)
    lb_rules.bind('<Key-w>', toggle_waive_selected)
    lb_rules.bind('<Key-W>', toggle_waive_selected)
    lb_rules.bind('<Double-Button-1>', toggle_waive_selected)
    lb_waived.bind('<Double-Button-1>', remove_selected_waived)
    top.bind("<Escape>", lambda e: top.destroy())
    def save_as_json_action():
        sel = fd.asksaveasfilename(parent=top, initialdir=os.path.dirname(DEFAULT_WAIVED_JSON), initialfile=cat_key + "_waived.json", filetypes=[("JSON files", "*.json"), ("All files", "*")])
        if sel:
            if save_waived_rules_json(waived_cfg, category=cat_key, json_path=safe_unicode(sel)):
                mb.showinfo("Saved", "Waived configuration saved to:\n" + safe_unicode(sel), parent=top)
            else:
                mb.showerror("Error", "Failed to save configuration.", parent=top)
    def load_json_action():
        sel = fd.askopenfilename(parent=top, initialdir=os.path.dirname(DEFAULT_WAIVED_JSON), filetypes=[("JSON files", "*.json"), ("All files", "*")])
        if sel and os.path.isfile(sel):
            loaded = load_waived_rules_json(category=cat_key, json_path=safe_unicode(sel))
            waived_cfg.clear()
            waived_cfg.update(loaded)
            save_waived_rules_json(waived_cfg, category=cat_key)
            refresh_rule_list()
            mb.showinfo("Loaded", "Loaded and applied waived rules:\n" + safe_unicode(sel), parent=top)
    f_bot = tk.Frame(top, bg="#EAEDED", padx=8, pady=4)
    f_bot.pack(fill='x')
    tk.Button(f_bot, text="Toggle Waive (w)", command=toggle_waive_selected, bg="#E67E22", fg="#FFFFFF", font=("Helvetica", 9, "bold")).pack(side='left', padx=3)
    tk.Button(f_bot, text="Remove from Waived", command=remove_selected_waived, bg="#C0392B", fg="#FFFFFF", font=("Helvetica", 9)).pack(side='left', padx=3)
    tk.Button(f_bot, text="Save As JSON...", command=save_as_json_action, bg="#27AE60", fg="#FFFFFF", font=("Helvetica", 9, "bold")).pack(side='left', padx=3)
    tk.Button(f_bot, text="Load JSON...", command=load_json_action, bg="#34495E", fg="#FFFFFF", font=("Helvetica", 9)).pack(side='left', padx=3)
    tk.Button(f_bot, text="Close", command=top.destroy).pack(side='right', padx=3)
    refresh_rule_list()

def find_proj_gds(proj_name, blk_name, cfg_layout_path="", blk_dir=""):
    """Project copy of the CFG GDS: HARD_MACROS/<block>/gds/<cfg gds filename>."""
    if proj_name and blk_name:
        gds_dir = home_path(proj_name, "HARD_MACROS", blk_name, "gds")
    elif blk_dir:
        gds_dir = os.path.join(blk_dir, "gds")
    else:
        return ""
    cfg_name = os.path.basename((cfg_layout_path or "").strip())
    if not cfg_name or not cfg_name.lower().endswith((".gds", ".gds.gz", ".oas")):
        return ""
    exact_path = os.path.join(gds_dir, cfg_name)
    if os.path.isfile(exact_path):
        return exact_path
    for f in list_dir_safe(gds_dir):
        if f.lower() == cfg_name.lower():
            return os.path.join(gds_dir, f)
    return ""

def read_block_cfg(blk_dir):
    """Return (cfg_path, cfg_dict) using: lvs/run, drc/run, lvs/std, drc/std,
    then other folders' dvgui_run.cfg, then other folders' dvgui.cfg."""
    cands = [os.path.join(blk_dir, "lvs", "dvgui_run.cfg"), os.path.join(blk_dir, "drc", "dvgui_run.cfg"),
             os.path.join(blk_dir, "lvs", "dvgui.cfg"), os.path.join(blk_dir, "drc", "dvgui.cfg")]
    others = []
    for child in sorted(list_dir_safe(blk_dir), key=lambda v: v.lower()):
        cp = os.path.join(blk_dir, child)
        if child.startswith('.') or child.lower() in ('lvs', 'drc', 'gds') or not os.path.isdir(cp):
            continue
        others.append(cp)
    cands += [os.path.join(f, 'dvgui_run.cfg') for f in others]
    cands += [os.path.join(f, 'dvgui.cfg') for f in others]
    for c in cands:
        if os.path.isfile(c):
            try:
                if os.path.getsize(c) == 0:
                    continue
            except Exception:
                continue
            return c, parse_cfg_file_dict(c)
    return "", {}

def create_block_readme(blk):
    blk_dir = blk.get("blk_dir", "")
    if not blk_dir:
        mb.showwarning("Warning", "Block directory not found!")
        return
    gds_dir = os.path.join(blk_dir, "gds")
    if not os.path.isdir(gds_dir):
        try:
            os.makedirs(gds_dir)
        except Exception as e:
            mb.showerror("Error", "Cannot create gds directory:\n" + safe_unicode(e))
            return
    file_lines = []
    try:
        p = sp.Popen(["ls", "-l"], cwd=gds_dir, stdout=sp.PIPE, stderr=sp.PIPE)
        out = safe_unicode(p.communicate()[0])
        for line in out.splitlines():
            ls = line.strip()
            if ls and not ls.startswith("total") and "README" not in ls:
                file_lines.append(ls)
    except Exception as e:
        log("> ls -l error: " + safe_unicode(e))
    top_cell = blk.get("layout_pri") or blk.get("block") or ""
    actual_gds_path = blk.get("proj_gds", "") if blk.get("proj_gds_exists") else ""
    if not actual_gds_path:
        cand_files = []
        for fn in list_dir_safe(gds_dir):
            fp = os.path.join(gds_dir, fn)
            if fn.lower().endswith(('.gds', '.gds.gz', '.oas')) and not fn.startswith('.') and os.path.isfile(fp):
                cand_files.append((fp, fn, os.path.getmtime(fp)))
        b_name_l = (blk.get("block") or "").lower()
        for fp, fn, mt in cand_files:
            if b_name_l and b_name_l in fn.lower():
                actual_gds_path = fp
                break
        if not actual_gds_path and cand_files:
            cand_files.sort(key=lambda x: x[2], reverse=True)
            actual_gds_path = cand_files[0][0]
    if actual_gds_path:
        gds_fname = os.path.basename(actual_gds_path)
        gds_md5 = get_file_md5_full(actual_gds_path)
    else:
        gds_fname = (blk.get("block", "") or "layout") + ".gds"
        gds_md5 = "-"
    readme_text = "\n".join([datetime.datetime.now().strftime("%Y%m%d:"), ""] + (file_lines + [""] if file_lines else []) +
                            ["top cell name:" + top_cell, "", "md5sum " + gds_fname + " " + gds_md5, ""])
    readme_path = os.path.join(gds_dir, "README")
    if os.path.isfile(readme_path) and not mb.askyesno("README", "README already exists:\n" + readme_path + "\n\nOverwrite?"):
        return
    try:
        write_text_file(readme_path, readme_text, 0o666)
        log("> Created README: " + readme_path)
        view_file_content(readme_path, "README Viewer")
    except Exception as e:
        mb.showerror("Write Error", "Cannot write README file:\n" + safe_unicode(e))

_block_scan_cache = {}
_block_scan_lock = threading.Lock()

def cache_get_block(key):
    _block_scan_lock.acquire()
    try:
        return _block_scan_cache.get(key)
    finally:
        _block_scan_lock.release()

def cache_put_block(key, value):
    _block_scan_lock.acquire()
    try:
        _block_scan_cache[key] = value
    finally:
        _block_scan_lock.release()

def cache_drop_block(key=None):
    _block_scan_lock.acquire()
    try:
        if key is None:
            _block_scan_cache.clear()
        else:
            _block_scan_cache.pop(key, None)
    finally:
        _block_scan_lock.release()

def scan_single_block_detail_data(p, blk):
    p = safe_unicode(p).strip()
    blk = safe_unicode(blk).strip()
    blk_dir = home_path(p, "HARD_MACROS", blk)
    lvs_dir = os.path.join(blk_dir, "lvs")
    lvs_rep = check_folder_verification_result("lvs", lvs_dir, "lvs")
    lvs_cfg_file, lvs_cfg_dict = read_block_cfg(blk_dir)
    layout_path = get_cfg_value(lvs_cfg_dict, "EMBED.LAYOUTPATH", "LAYOUTPATH", "LAYOUT PATH")
    layout_pri = get_cfg_value(lvs_cfg_dict, "EMBED.LAYOUTPRIMARY", "LAYOUTPRIMARY", "LAYOUT PRIMARY")
    cdl_path = get_cfg_value(lvs_cfg_dict, "EMBED.SOURCEPATH", "EMBED.CDLPATH", "CDLPATH", "SOURCEPATH", "CDL PATH", "SOURCE PATH")
    cdl_pri = get_cfg_value(lvs_cfg_dict, "EMBED.SOURCEPRIMARY", "EMBED.CDLPRIMARY", "CDLPRIMARY", "SOURCEPRIMARY", "CDL PRIMARY", "SOURCE PRIMARY")
    layout_path = resolve_path(layout_path, base_dir=blk_dir) if layout_path else ""
    cdl_path = resolve_path(cdl_path, base_dir=blk_dir) if cdl_path else ""
    cfg_gds = layout_path
    cfg_gds_exists = bool(cfg_gds and os.path.isfile(cfg_gds))
    cfg_gds_md5 = get_file_md5_last6(cfg_gds) if cfg_gds_exists else "-"
    cfg_gds_time = format_file_time(cfg_gds) if cfg_gds_exists else "-"
    cfg_gds_mtime = os.path.getmtime(cfg_gds) if cfg_gds_exists else 0
    proj_gds = find_proj_gds(p, blk, layout_path, blk_dir=blk_dir)
    proj_gds_exists = bool(proj_gds and os.path.isfile(proj_gds))
    if proj_gds_exists and cfg_gds_exists and os.path.realpath(proj_gds) == os.path.realpath(cfg_gds):
        proj_gds_md5 = cfg_gds_md5
    else:
        proj_gds_md5 = get_file_md5_last6(proj_gds) if proj_gds_exists else "-"
    proj_gds_time = format_file_time(proj_gds) if proj_gds_exists else "Miss"
    gds_issues = []
    cfg_gds_name = os.path.basename(cfg_gds) if cfg_gds else ""
    if not cfg_gds_exists or not proj_gds_exists:
        gds_status = "MISS"
        gds_status_desc = "MISS: expected HARD_MACROS/%s/gds/%s" % (blk, cfg_gds_name or "<CFG_GDS_NAME>")
        if not cfg_gds_exists:
            gds_issues.append("CFG GDS MISS")
        if not proj_gds_exists:
            gds_issues.append("Project GDS MISS: " + (cfg_gds_name or "CFG filename unavailable"))
        gds_is_ok = False
    elif cfg_gds_md5 not in ("-", "Err") and proj_gds_md5 not in ("-", "Err") and cfg_gds_md5 != proj_gds_md5:
        gds_status = "GDS_MISMATCH(CFG!=Proj)"
        gds_status_desc = "GDS Mismatch: CFG(" + cfg_gds_md5 + ") != Proj(" + proj_gds_md5 + ")"
        gds_issues.append("GDS Mismatch (Proj != CFG)")
        gds_is_ok = False
    else:
        gds_status = "GDS_MATCH"
        gds_status_desc = "GDS Matched"
        gds_is_ok = True
    cdl_exists = bool(cdl_path and os.path.isfile(cdl_path))
    cdl_time_str = format_file_time(cdl_path) if cdl_exists else ("Not Found" if cdl_path else "-")
    cdl_md5 = get_file_md5_last6(cdl_path) if cdl_exists else "-"
    layout_owner = "-"
    for cand in (os.path.join(blk_dir, "gds"), blk_dir, lvs_dir):
        if os.path.isdir(cand):
            layout_owner = get_path_owner(cand)
            if layout_owner != "-":
                break
    rd_owner = "-"
    if cdl_exists:
        rd_owner = get_path_owner(cdl_path)
    if rd_owner == "-":
        rd = extract_rd_from_source_path(cdl_path)
        rd_dir = home_path(p, "FROM_DESIGN", rd) if rd else home_path(p, "FROM_DESIGN")
        if os.path.isdir(rd_dir):
            rd_owner = get_path_owner(rd_dir)
    subdirs = sorted([d for d in list_dir_safe(blk_dir) if is_verify_subdir(blk_dir, d)])
    folder_statuses = []
    is_all_time_ok = True
    time_issues = []
    for sub in subdirs:
        sub_path = os.path.join(blk_dir, sub)
        sub_cfg_run = os.path.join(sub_path, "dvgui_run.cfg")
        has_run_cfg = False
        try:
            has_run_cfg = os.path.isfile(sub_cfg_run) and os.path.getsize(sub_cfg_run) > 0
        except Exception:
            pass
        sub_cfg_file = sub_cfg_run if has_run_cfg else ""
        sub_cfg_mtime = os.path.getmtime(sub_cfg_file) if has_run_cfg else 0
        sub_dict = parse_cfg_file_dict(sub_cfg_file) if has_run_cfg else {}
        sub_veri_res = check_folder_verification_result(sub, sub_path, sub.lower())
        sub_lp = get_cfg_value(sub_dict, "EMBED.LAYOUTPATH", "LAYOUTPATH")
        sub_lp_res = resolve_path(sub_lp, base_dir=blk_dir) if sub_lp else cfg_gds
        sub_lp_ok = bool(sub_lp_res and os.path.isfile(sub_lp_res))
        # Both GDS mtime and dvgui_run.cfg mtime come from the file server, so
        # they are compared directly (no local-clock correction).
        sub_lp_mtime = os.path.getmtime(sub_lp_res) if sub_lp_ok else 0
        sub_lp_time_str = format_file_time(sub_lp_res, with_year=False) if sub_lp_ok else "-"
        sub_lp_md5 = get_file_md5_last6(sub_lp_res) if sub_lp_ok else "-"
        log_status, log_short, log_full, log_epoch, log_target_path = get_calibre_log_info(sub_path, sub)
        def compare_times():
            if sub_lp_mtime and sub_cfg_mtime:
                diff_sec = sub_cfg_mtime - sub_lp_mtime
                if diff_sec >= 0:
                    return "OK", "<(" + format_seconds_diff(diff_sec) + ")"
                time_issues.append("OUTDATED")
                return "OUTDATED", ">(" + format_seconds_diff(-diff_sec) + ")"
            return None, None
        if log_status == "RUNNING":
            time_status, time_diff_desc = "RUNNING", log_short
            cfg_time_str, cfg_time_full, time_display_status = log_short, log_full, "RUNNING"
        elif log_status == "ABNORMAL":
            cfg_time_str = format_file_time(sub_cfg_run, with_year=False) if has_run_cfg else "MISS"
            cfg_time_full = format_file_time(sub_cfg_run) if has_run_cfg else "MISS"
            time_display_status = "ABNORMAL"
            time_status, time_diff_desc = compare_times()
            if time_status is None:
                time_status, time_diff_desc = "ABNORMAL", "MISS"
                time_issues.append("ERROR")
            if time_status != "OK":
                is_all_time_ok = False
        elif log_status == "MISS":
            time_status, time_diff_desc = "NOT_RUN", "MISS"
            cfg_time_str = cfg_time_full = "miss"
            time_display_status = "MISS"
            is_all_time_ok = False
            time_issues.append("NOT_RUN")
        else:
            cfg_time_str, cfg_time_full, time_display_status = log_short, log_full, "COMPLETED"
            if not sub_lp_mtime:
                time_status, time_diff_desc = "NO_GDS(CFG)", "NO_GDS"
                is_all_time_ok = False
                time_issues.append("NO_GDS(CFG)")
            else:
                time_status, time_diff_desc = compare_times()
                if time_status is None:
                    time_status, time_diff_desc = "OUTDATED", "MISS"
                    time_issues.append("OUTDATED")
                if time_status != "OK":
                    is_all_time_ok = False
        folder_statuses.append({
            "folder": sub, "folder_path": sub_path, "log_path": log_target_path, "log_epoch": log_epoch,
            "cfg_file": sub_cfg_file, "has_run_cfg": has_run_cfg, "cfg_exists": has_run_cfg,
            "cfg_mtime": sub_cfg_mtime, "cfg_time_str": cfg_time_str, "cfg_time_full": cfg_time_full,
            "time_display_status": time_display_status, "cfg_file_md5": "-", "time_status": time_status,
            "time_diff_desc": time_diff_desc, "cfg_match": True, "cfg_match_desc": "CFG validation disabled",
            "diff_items": [], "layout_path": sub_lp, "layout_path_resolved": sub_lp_res,
            "sub_lp_time_str": sub_lp_time_str, "sub_lp_md5": sub_lp_md5,
            "layout_pri": get_cfg_value(sub_dict, "EMBED.LAYOUTPRIMARY"),
            "src_path": get_cfg_value(sub_dict, "EMBED.SOURCEPATH"),
            "src_pri": get_cfg_value(sub_dict, "EMBED.SOURCEPRIMARY"),
            "veri_res": sub_veri_res, "log_status": log_status
        })
    if not folder_statuses:
        is_all_time_ok = False
    return {
        "block": blk, "scanned": True, "scan_time": time.time(), "blk_dir": blk_dir,
        "layout_owner": layout_owner, "rd_owner": rd_owner, "lvs_dir": lvs_dir,
        "lvs_cfg_file": lvs_cfg_file, "cfg_path_source": lvs_cfg_file, "lvs_cfg_exists": bool(lvs_cfg_file),
        "lvs_rep": lvs_rep, "proj_gds": proj_gds, "proj_gds_exists": proj_gds_exists,
        "proj_gds_md5": proj_gds_md5, "proj_gds_time": proj_gds_time, "cfg_gds": cfg_gds,
        "cfg_gds_exists": cfg_gds_exists, "cfg_gds_md5": cfg_gds_md5, "cfg_gds_time": cfg_gds_time,
        "user_gds": cfg_gds, "user_gds_exists": cfg_gds_exists, "user_gds_md5": cfg_gds_md5, "user_gds_time": cfg_gds_time,
        "gds_status": gds_status, "gds_status_desc": gds_status_desc, "gds_issues": gds_issues, "gds_is_ok": gds_is_ok,
        "layout_path": layout_path, "layout_pri": layout_pri, "cdl_path": cdl_path, "cdl_exists": cdl_exists,
        "cdl_time_str": cdl_time_str, "cdl_md5": cdl_md5, "cdl_pri": cdl_pri,
        "folder_statuses": folder_statuses, "is_all_time_ok": is_all_time_ok, "is_all_cfg_matched": True,
        "time_issues": time_issues, "cfg_mismatches": [],
    }

_block_health_scan_token = 0
_health_monitor_timer_id = None
_health_monitor_active = False
_last_monitored_target = ""
_last_health_snapshot = None
_last_health_has_running = [False]
_last_health_full_scan = [0.0]

def make_health_tooltip(cat, status_text, file_path, extra_desc="", is_rep=False):
    lines = ["【類別】 " + safe_unicode(cat), "【狀態】 " + safe_unicode(status_text)]
    if extra_desc:
        lines.append("【說明】 " + safe_unicode(extra_desc))
    if file_path and os.path.exists(file_path):
        try:
            ago = format_seconds_diff(server_now() - os.path.getmtime(file_path)) + " ago"
            lines.append("【時間】 " + format_file_time(file_path) + " (" + ago + ")")
        except Exception:
            lines.append("【時間】 -")
        lines.append("【位置】 " + safe_unicode(file_path))
    else:
        lines.append("【時間】 - (尚未產出)")
        lines.append("【位置】 " + (safe_unicode(file_path) if file_path else "尚未產生檔案"))
    lines.append("(點擊開啟報表 .rep)" if (is_rep or cat in ("LVS", "JUMP")) else "(點擊開啟規則檢視與 Waive 介面)")
    return "\n".join(lines)

def make_gds_tooltip(status_text, gds_path, md5_val):
    lines = ["【類別】 GDS", "【狀態】 " + safe_unicode(status_text)]
    if gds_path and os.path.exists(gds_path):
        try:
            ago = format_seconds_diff(server_now() - os.path.getmtime(gds_path)) + " ago"
            lines.append("【時間】 " + format_file_time(gds_path) + " (" + ago + ")")
        except Exception:
            lines.append("【時間】 -")
        lines.append("【校驗】 MD5: " + safe_unicode(md5_val))
        lines.append("【位置】 " + safe_unicode(gds_path))
        lines.append("(點擊複製路徑並開啟 GDS 校驗詳細視窗)")
    else:
        lines.append("【位置】 尚未找到實體 GDS 檔案")
        lines.append("(點擊檢視 GDS 比對詳細資訊)")
    return "\n".join(lines)

def open_gds_viewer_or_copy(proj_gds, proj_md5, cfg_gds, cfg_md5, blk_name=""):
    target_p = proj_gds if (proj_gds and os.path.isfile(proj_gds)) else (cfg_gds if (cfg_gds and os.path.isfile(cfg_gds)) else "")
    if target_p:
        try:
            w.clipboard_clear()
            w.clipboard_append(target_p)
            log("> Copied GDS path: " + target_p)
        except Exception:
            pass
    top = tk.Toplevel(w)
    top.title("GDS Info & MD5 Check - " + (blk_name or "[No Block]"))
    top.geometry("760x360")
    top.bind("<Escape>", lambda e: top.destroy())
    f_head = tk.Frame(top, bg="#2C3E50", padx=10, pady=8)
    f_head.pack(fill='x')
    lbl_status_head = tk.Label(f_head, text="GDS files (press the button below for a full MD5 compare)", font=("Helvetica", 10, "bold"), fg="#ECF0F1", bg="#2C3E50", image=get_icon("chip", "#ECF0F1") or "", compound='left')
    lbl_status_head.pack(anchor='w')
    f_body = tk.Frame(top, padx=12, pady=10)
    f_body.pack(fill='both', expand=True)
    p_exists = bool(proj_gds and os.path.isfile(proj_gds))
    c_exists = bool(cfg_gds and os.path.isfile(cfg_gds))
    f_p = tk.LabelFrame(f_body, text="1. Project GDS (HARD_MACROS)", font=("Helvetica", 9, "bold"), padx=8, pady=6)
    f_p.pack(fill='x', pady=4)
    ent_p = _readonly_entry(f_p, proj_gds if p_exists else "File not found", fg="#1E8449" if p_exists else "#C0392B")
    ent_p.pack(fill='x')
    f_c = tk.LabelFrame(f_body, text="2. GDS in CFG (LayoutPath)", font=("Helvetica", 9, "bold"), padx=8, pady=6)
    f_c.pack(fill='x', pady=4)
    ent_c = _readonly_entry(f_c, cfg_gds if c_exists else "Not set or missing: " + safe_unicode(cfg_gds or "-"), fg="#1E8449" if c_exists else "#C0392B")
    ent_c.pack(fill='x')
    f_bot = tk.Frame(top, padx=10, pady=8)
    f_bot.pack(fill='x')
    def show_result(p_md5, c_md5):
        if p_exists:
            _set_readonly_entry(ent_p, "MD5 " + p_md5 + " | " + proj_gds)
        if c_exists:
            _set_readonly_entry(ent_c, "MD5 " + c_md5 + " | " + cfg_gds)
        if p_md5 not in ("-", "Err") and p_md5 == c_md5:
            lbl_status_head.config(text="GDS MD5 MATCH (" + p_md5[-6:] + ")", fg="#2ECC71", image=get_icon("check", "#2ECC71") or "")
        elif p_md5 not in ("-", "Err") and c_md5 not in ("-", "Err"):
            lbl_status_head.config(text="GDS MISMATCH (" + p_md5[-6:] + " != " + c_md5[-6:] + ")", fg="#E74C3C", image=get_icon("cross", "#E74C3C") or "")
        else:
            lbl_status_head.config(text="MD5 done: Proj(" + p_md5 + ") / CFG(" + c_md5 + ")", fg="#F1C40F", image=get_icon("warn", "#F1C40F") or "")
        btn_calc.config(text="Recalculate MD5", state="normal")
    def do_calc_md5():
        btn_calc.config(text="Calculating...", state="disabled")
        def worker():
            p_md5 = get_file_md5_full(proj_gds) if p_exists else "-"
            c_md5 = get_file_md5_full(cfg_gds) if c_exists else "-"
            run_on_main(show_result, p_md5, c_md5)
        start_daemon_thread(worker)
    btn_calc = tk.Button(f_bot, text="Compute MD5", command=do_calc_md5, bg="#2980B9", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=10)
    btn_calc.pack(side='left')
    tk.Button(f_bot, text="Close (ESC)", command=top.destroy, bg="#95A5A6", fg="#FFFFFF", font=("Helvetica", 9), padx=10).pack(side='right')

VIOLATION_COLOR = "#E67E22"

KNOWN_VERIFY_DIRS = ("drc", "lvs", "aerc", "ant", "jump", "focalcheck", "erc", "lvl", "dfm", "esd", "pert")

def is_verify_subdir(parent, name):
    """A block subfolder is a verification folder when it is a known category
    or dvgui has been used in it (dvgui.cfg / dvgui_run.cfg). Skips gds,
    layout_out, backups and other helper folders that used to show up as MISS."""
    nl = name.lower()
    if name.startswith('.') or nl == 'gds' or nl in GARBAGE_DIRS:
        return False
    p = os.path.join(parent, name)
    if not os.path.isdir(p):
        return False
    if nl in KNOWN_VERIFY_DIRS:
        return True
    return os.path.isfile(os.path.join(p, "dvgui.cfg")) or os.path.isfile(os.path.join(p, "dvgui_run.cfg"))

def scan_single_block_health(target_dir, blk_name="", proj_name="", layout_path_val=""):
    results = []
    if not target_dir or not os.path.isdir(target_dir):
        return results
    subdirs = [d for d in list_dir_safe(target_dir) if is_verify_subdir(target_dir, d)]
    priority_order = {"drc": 0, "lvs": 1, "aerc": 2, "ant": 3, "jump": 4, "focalcheck": 5}
    subdirs.sort(key=lambda name: (priority_order.get(name.lower(), 99), name.lower()))
    for sub in subdirs:
        sub_p = os.path.join(target_dir, sub)
        cat_u = sub.upper()
        log_st, log_sh, log_fl, log_ep, tgt_log = get_calibre_log_info(sub_p, sub)
        is_rep_tool = sub.lower() in ("lvs", "jump")
        veri_res = check_folder_verification_result(sub, sub_p, sub.lower())
        active_errors = veri_res.get("active_errs", 0)
        if sub.lower() == "lvs":
            target_file = veri_res.get("file") or find_lvs_report(sub_p)
            open_cmd = lambda f=target_file, b=blk_name, t=cat_u: open_report_viewer(f, t + " Report", b)
        elif sub.lower() == "jump":
            target_file = veri_res.get("file", "")
            open_cmd = lambda f=target_file, b=blk_name: open_interactive_rule_viewer("jump", f, b, True)
        else:
            target_file = veri_res.get("file") or find_drc_db(sub_p)
            open_cmd = lambda f=target_file, b=blk_name, s=sub: open_interactive_rule_viewer(s, f, b, False)
        if log_st == "RUNNING":
            results.append({"category": cat_u, "label": log_sh, "color": "#F1C40F", "fg": "#000000", "status": "RUNNING", "is_fail": False, "icon": "clock",
                            "tooltip": make_health_tooltip(cat_u, log_fl, tgt_log, "正在背景執行中\nLog: " + safe_unicode(tgt_log), is_rep=is_rep_tool),
                            "command": open_cmd})
        elif log_st == "ABNORMAL":
            err_cmd = lambda f=tgt_log, b=blk_name, t=cat_u: open_report_viewer(f, t + " Error LOG", b)
            results.append({"category": cat_u, "label": "ERR", "color": "#C0392B", "fg": "#FFFFFF", "status": "ERROR", "is_fail": True, "icon": "cross",
                            "tooltip": make_health_tooltip(cat_u, "ERROR", tgt_log, "執行異常 (Log 最後一行包含 ERROR)；點擊開啟 Log"),
                            "command": err_cmd})
        elif log_st == "COMPLETED":
            if is_rep_tool and sub.lower() == "lvs":
                failed = veri_res.get("status") in ("FAIL", "ERROR")
                label = "DIFF" if failed else ("PASS" if veri_res.get("status") == "PASS" else "?")
            else:
                failed = active_errors > 0
                label = str(active_errors)
            results.append({"category": cat_u, "label": label, "color": VIOLATION_COLOR if failed else "#27AE60", "fg": "#FFFFFF",
                            "status": "COMPLETED", "is_fail": failed, "icon": "warn" if failed else "check",
                            "tooltip": make_health_tooltip(cat_u, "FAIL" if failed else "PASS", tgt_log,
                                                           veri_res.get("summary", "") + "\n檔案: " + safe_unicode(veri_res.get("file", "")) + "\n完成時間: " + safe_unicode(log_fl) +
                                                           (("\n注意: " + veri_res["summary_mismatch"]) if veri_res.get("summary_mismatch") else ""), is_rep=is_rep_tool),
                            "command": open_cmd})
        else:
            results.append({"category": cat_u, "label": "--", "color": "#7F8C8D", "fg": "#FFFFFF", "status": "NO_LOG", "is_fail": False, "icon": None,
                            "tooltip": make_health_tooltip(cat_u, "NO LOG", sub_p, "尚未執行或無 Log", is_rep=is_rep_tool),
                            "command": open_cmd})
    # GDS badge uses the block's own CFG LayoutPath (not the main form value).
    cfg_file, cfg_dict = read_block_cfg(target_dir)
    cfg_lp = get_cfg_value(cfg_dict, "EMBED.LAYOUTPATH", "LAYOUTPATH") or (layout_path_val or "").strip()
    cfg_gds = resolve_path(cfg_lp, base_dir=target_dir) if cfg_lp else ""
    proj_gds = find_proj_gds(proj_name, blk_name, cfg_gds, blk_dir=target_dir)
    cmd_gds = lambda pg=proj_gds, cg=cfg_gds, bn=blk_name: open_gds_viewer_or_copy(pg, "-", cg, "-", bn)
    if proj_gds and os.path.isfile(proj_gds):
        results.append({"category": "GDS", "label": "OK", "color": "#27AE60", "status": "PASS", "is_fail": False, "icon": "chip",
                        "tooltip": make_gds_tooltip("計畫 GDS 存在 (點擊開啟並校驗 MD5)", proj_gds, "-"), "command": cmd_gds})
    elif cfg_gds and os.path.isfile(cfg_gds):
        results.append({"category": "GDS", "label": "NOT IN PROJ", "color": VIOLATION_COLOR, "status": "FAIL", "is_fail": True, "icon": "chip",
                        "tooltip": make_gds_tooltip("CFG GDS 存在，但未放入 HARD_MACROS/%s/gds" % blk_name, cfg_gds, "-"), "command": cmd_gds})
    else:
        results.append({"category": "GDS", "label": "NO GDS", "color": "#7F8C8D", "status": "NOT_RUN", "is_fail": False, "icon": "chip",
                        "tooltip": make_gds_tooltip("找不到 GDS 檔案", "", "-"), "command": cmd_gds})
    return results

def get_current_active_block_context():
    is_rule = (ui_val("dir_mode_var") or "rule") == "rule"
    p = ui_val("project_var").strip()
    b = ui_val("block_var").strip()
    d = ui_val("de_var").strip()
    if is_rule and p and b:
        target = home_path(p, "HARD_MACROS", b)
        if os.path.isdir(target):
            return target, b, p
        if d and os.path.isdir(d):
            return d, b, p
        return target, b, p
    if d:
        base_b = os.path.basename(d.rstrip('/')) if os.path.isdir(d) else (b or "BLOCK")
        return d, base_b, p
    if b and p:
        return home_path(p, "HARD_MACROS", b), b, p
    return "", b, p

def apply_block_health_results(results, target_dir, blk_name):
    if 'f_bh_badges' not in globals() or not f_bh_badges.winfo_exists():
        return
    for child in f_bh_badges.winfo_children():
        try:
            child.destroy()
        except Exception:
            pass
    if 'lbl_bh_cell' in globals() and lbl_bh_cell.winfo_exists():
        lbl_bh_cell.config(text=blk_name if blk_name else "[No Block]", fg="#F4D03F" if blk_name else "#BDC3C7")
    if not results:
        msg = "No verification folders" if (target_dir and blk_name and os.path.isdir(target_dir)) else ("Directory not found" if blk_name else "No active block selected")
        tk.Label(f_bh_badges, text=msg, font=("Helvetica", 8, "italic"), fg="#95A5A6", bg="#1C2833").pack(side='left', padx=4)
        lbl_bh_summary.config(text="", image="")
        btn_bh_refresh.config(text="scan", bg="#34495E", fg="#FFFFFF")
        recolor_button_icon(btn_bh_refresh)
        return
    fail_count = running_count = error_count = completed_count = 0
    for item in results:
        cat = item["category"]
        st = item.get("status", "")
        is_f = item.get("is_fail", False)
        btn_fg = item.get("fg", "#FFFFFF")
        if st == "RUNNING":
            running_count += 1
        elif st == "ERROR":
            error_count += 1
        elif st == "COMPLETED":
            completed_count += 1
            if is_f:
                fail_count += 1
        elif cat == "GDS" and st == "FAIL":
            fail_count += 1
        cmd = item.get("command")
        btn = tk.Button(f_bh_badges, text=cat + ": " + item["label"], font=("Helvetica", 8, "bold"),
                        bg=item["color"], fg=btn_fg, relief="flat", padx=5, pady=1,
                        activebackground=item["color"], activeforeground=btn_fg, cursor="hand2" if cmd else "arrow")
        icon_img = get_icon(item.get("icon"), btn_fg) if item.get("icon") else None
        if icon_img is not None:
            btn.config(image=icon_img, compound='left')
        btn._icon_done = True
        if cmd:
            btn.config(command=cmd)
        btn.pack(side='left', padx=2)
        if item.get("tooltip"):
            ToolTip(btn, item["tooltip"])
    _last_health_has_running[0] = running_count > 0
    if _bh_auto_wrap[0]:
        refresh_fixed_auto_wrap(f_bh_badges)
    if running_count > 0:
        lbl_bh_summary.config(text="%d RUNNING" % running_count, fg="#F1C40F", image=get_icon("clock", "#F1C40F") or "", compound='left')
    elif error_count > 0:
        lbl_bh_summary.config(text="%d Error" % error_count, fg="#E74C3C", image=get_icon("cross", "#E74C3C") or "", compound='left')
    elif fail_count > 0:
        lbl_bh_summary.config(text="%d Violations" % fail_count, fg=VIOLATION_COLOR, image=get_icon("warn", VIOLATION_COLOR) or "", compound='left')
    elif completed_count > 0:
        lbl_bh_summary.config(text="%d Done" % completed_count, fg="#2ECC71", image=get_icon("check", "#2ECC71") or "", compound='left')
    else:
        lbl_bh_summary.config(text="No runs", fg="#BDC3C7", image="")
    if error_count > 0:
        btn_bh_refresh.config(text="scan", bg="#C0392B", fg="#FFFFFF")
    elif fail_count > 0:
        btn_bh_refresh.config(text="scan", bg=VIOLATION_COLOR, fg="#FFFFFF")
    elif running_count > 0:
        btn_bh_refresh.config(text="scan", bg="#F1C40F", fg="#000000")
    else:
        btn_bh_refresh.config(text="scan", bg="#27AE60" if completed_count > 0 else "#34495E", fg="#FFFFFF")
    recolor_button_icon(btn_bh_refresh)

_prev_running_cats = {}

def notify_finished_runs(results, blk_name):
    """Pop a small notice when a category changes RUNNING -> finished."""
    key = blk_name
    now_running = set([r["category"] for r in results if r.get("status") == "RUNNING"])
    prev = _prev_running_cats.get(key, set())
    finished = [r for r in results if r["category"] in prev and r["category"] not in now_running]
    _prev_running_cats[key] = now_running
    for r in finished:
        msg = "%s %s finished: %s" % (blk_name, r["category"], r.get("label", ""))
        log("> " + msg)
        try:
            w.bell()
        except Exception:
            pass
        try:
            sp.Popen(["notify-send", "dvgui", msg], stdout=open(os.devnull, 'wb'), stderr=open(os.devnull, 'wb'))
        except Exception:
            pass

def on_manual_scan_click():
    btn_bh_refresh.config(text="scan.", bg="#F39C12", fg="#000000")
    recolor_button_icon(btn_bh_refresh)
    trigger_block_health_refresh(is_manual=True)

def sync_verify_page_from_status_refresh():
    """Refresh the verify page (background) when the status bar refreshes."""
    try:
        if 'mode_var' in globals() and mode_var.get() == 'verify':
            refresh_verify_mgmt_ui(force=True)
    except Exception as exc:
        log("! Verify-page synchronized refresh failed: " + safe_unicode(exc))

def trigger_block_health_refresh(is_manual=False):
    global _block_health_scan_token, _last_monitored_target
    _block_health_scan_token += 1
    cur_token = _block_health_scan_token
    target_dir, blk_name, proj_name = get_current_active_block_context()
    _last_monitored_target = target_dir
    has_any = bool(target_dir and os.path.isdir(target_dir) and
                   [d for d in list_dir_safe(target_dir) if not d.startswith('.') and d.lower() != 'gds' and os.path.isdir(os.path.join(target_dir, d))])
    if not has_any:
        stop_block_health_monitor()
        apply_block_health_results([], target_dir, blk_name)
        lbl_bh_summary.config(text="Sleep (no verify folders)", fg="#95A5A6", image="")
        btn_bh_refresh.config(text="sleep", bg="#34495E", fg="#95A5A6")
        recolor_button_icon(btn_bh_refresh)
        sync_verify_page_from_status_refresh()
        return
    if not _health_monitor_active:
        start_block_health_monitor()
    lbl_bh_summary.config(text="Scanning...", fg="#F39C12", image=get_icon("refresh", "#F39C12") or "", compound='left')
    lp_val = var_layout_path.get().strip() if 'var_layout_path' in globals() else ""
    _last_health_full_scan[0] = time.time()
    def _worker():
        try:
            res = scan_single_block_health(target_dir, blk_name, proj_name, lp_val)
        except Exception as e:
            log("> Health scan error: " + safe_unicode(e))
            res = None
        run_on_main(_apply, res)
    def _apply(res):
        if cur_token != _block_health_scan_token or res is None:
            return
        apply_block_health_results(res, target_dir, blk_name)
        notify_finished_runs(res, blk_name)
        sync_verify_page_from_status_refresh()
    start_daemon_thread(_worker)

def start_block_health_monitor():
    global _health_monitor_active, _health_monitor_timer_id
    if _health_monitor_timer_id is not None:
        try:
            w.after_cancel(_health_monitor_timer_id)
        except Exception:
            pass
    _health_monitor_active = True
    try:
        _health_monitor_timer_id = w.after(2500, _health_monitor_tick)
    except Exception:
        _health_monitor_timer_id = None

def stop_block_health_monitor():
    global _health_monitor_active, _health_monitor_timer_id, _last_health_snapshot
    _health_monitor_active = False
    _last_health_snapshot = None
    if _health_monitor_timer_id is not None:
        try:
            w.after_cancel(_health_monitor_timer_id)
        except Exception:
            pass
        _health_monitor_timer_id = None

def _cheap_block_snapshot(target_dir):
    """stat-only snapshot: (folder, newest log/db/rep mtime+size, cfg mtime)."""
    snap = []
    for sub in sorted(list_dir_safe(target_dir)):
        sub_p = os.path.join(target_dir, sub)
        if not is_verify_subdir(target_dir, sub):
            continue
        newest = (0, 0)
        for f in list_dir_safe(sub_p):
            fl = f.lower()
            if fl.endswith(('.log', '.db', '.rep', '.report', '.softchk', '.summary')) or fl == 'dvgui_run.cfg':
                sig = _file_sig(os.path.join(sub_p, f))
                if sig and sig[0] > newest[0]:
                    newest = sig
        snap.append((sub, newest))
    return tuple(snap)

_health_tick_busy = [False]

def _health_monitor_tick():
    """Every 3 s: stat-only change check in a worker thread; full scan only on change."""
    global _health_monitor_timer_id
    _health_monitor_timer_id = None
    if not _health_monitor_active:
        return
    def reschedule():
        global _health_monitor_timer_id
        if _health_monitor_active and _health_monitor_timer_id is None:
            try:
                _health_monitor_timer_id = w.after(3000, _health_monitor_tick)
            except Exception:
                _health_monitor_timer_id = None
    if _health_tick_busy[0]:
        reschedule()
        return
    _health_tick_busy[0] = True
    def work():
        target_dir, blk_name, proj_name = get_current_active_block_context()
        if not target_dir or not os.path.isdir(target_dir):
            return None
        return ((target_dir, _cheap_block_snapshot(target_dir)), _compute_auto_time_inputs())
    def done(res):
        global _last_health_snapshot
        _health_tick_busy[0] = False
        if res is None:
            stop_block_health_monitor()
            return
        current, time_inputs = res
        update_auto_time_correction_from_cfg(precomputed=time_inputs)
        running_refresh_due = _last_health_has_running[0] and (time.time() - _last_health_full_scan[0] > 15)
        if current != _last_health_snapshot or running_refresh_due:
            _last_health_snapshot = current
            trigger_block_health_refresh()
        reschedule()
    run_in_background(capture_ui_snapshot(), work, done)

def open_block_verify_detail(blk=None):
    if blk and isinstance(blk, dict) and blk.get("block"):
        block_var.set(blk.get("block"))
    switch_to_app_mode("verify")

def load_block_to_main(blk):
    b = blk.get("block", "")
    with AutoFill():
        if b:
            block_var.set(b)
        if blk.get("blk_dir"):
            de_var.set(blk["blk_dir"])
        for key, var in (("layout_path", var_layout_path), ("layout_pri", var_layout_pri), ("cdl_path", var_src_path), ("cdl_pri", var_src_pri)):
            if blk.get(key):
                var.set(blk[key])
    for k in ("src_path", "layout_path"):
        _auto_values.pop(k, None)
    lp = resolve_path(var_layout_path.get())
    if lp and os.path.isfile(lp):
        use_gds_var.set(0)
        toggle_gds_menu()
    check_embed_statuses()
    log("> Loaded block " + b + " into main configuration.")

_verify_scan_busy = [False]
_verify_scan_pending = [False]
_vm_cfg_gds_selected_path = ""

def refresh_verify_mgmt_ui(event=None, force=False):
    """Scan the current block in a background thread, then render."""
    p_val = project_var.get().strip()
    b_val = block_var.get().strip()
    if not p_val or not b_val:
        render_verify_mgmt_cards()
        return
    have_cache = cache_get_block((p_val, b_val)) is not None
    if have_cache and not force:
        render_verify_mgmt_cards()
        return
    if _verify_scan_busy[0]:
        _verify_scan_pending[0] = True
        return
    _verify_scan_busy[0] = True
    try:
        btn_vm_refresh.config(state="disabled")
    except Exception:
        pass
    if not have_cache:
        render_verify_mgmt_cards()  # first time only: "Scanning..." placeholder
    busy_begin("verify", "verification results")
    def worker():
        try:
            data = scan_single_block_detail_data(p_val, b_val)
            cache_put_block((p_val, b_val), data)
        except Exception as e:
            log("> Verify scan error: " + safe_unicode(e))
        run_on_main(done)
    def done():
        _verify_scan_busy[0] = False
        busy_end("verify")
        try:
            btn_vm_refresh.config(state="normal")
        except Exception:
            pass
        if _verify_scan_pending[0]:
            _verify_scan_pending[0] = False
            refresh_verify_mgmt_ui()
        else:
            render_verify_mgmt_cards()
    start_daemon_thread(worker)

def select_vm_cfg_gds_baseline(path_value):
    global _vm_cfg_gds_selected_path
    try:
        _vm_cfg_gds_selected_path = os.path.normcase(os.path.realpath(os.path.abspath(path_value))) if path_value else ""
    except Exception:
        _vm_cfg_gds_selected_path = safe_unicode(path_value).strip()
    render_verify_mgmt_cards(force_rebuild=True)
    return "break"

def show_path_tail(entry):
    """Scroll a path field so the file name (end) is visible, unless the user is editing it."""
    def _do():
        try:
            if entry.winfo_exists() and entry.focus_get() is not entry and '/' in entry.get():
                entry.xview_moveto(1.0)
        except Exception:
            pass
    try:
        entry.after_idle(_do)
    except Exception:
        pass

def _make_tail_callback(entry):
    def cb(*args):
        show_path_tail(entry)
    return cb

def install_path_tail_view(root_widget):
    """Every Entry showing a path keeps its file name visible after (auto) changes."""
    stack = [root_widget]
    while stack:
        wdg = stack.pop()
        try:
            stack.extend(wdg.winfo_children())
            if wdg.winfo_class() != 'Entry' or getattr(wdg, '_tail_installed', False):
                continue
            wdg._tail_installed = True
            var_name = str(wdg.cget('textvariable') or '')
            if var_name:
                cb = wdg.register(_make_tail_callback(wdg))
                wdg.tk.call('trace', 'variable', var_name, 'w', cb)
            wdg.bind("<FocusOut>", lambda ev: show_path_tail(ev.widget), add="+")
            wdg.bind("<Configure>", lambda ev: show_path_tail(ev.widget), add="+")
            show_path_tail(wdg)
        except Exception:
            pass

def _readonly_entry(parent, value, font=("Courier", 8), bg="#F7F9F9", fg="#17202A"):
    """Selectable, copyable, read-only single-line text field."""
    value_var = tk.StringVar(value=safe_unicode(value or "-"))
    entry = tk.Entry(parent, textvariable=value_var, font=font, readonlybackground=bg, fg=fg, relief='flat')
    entry.config(state='readonly')
    entry._readonly_value_var = value_var
    show_path_tail(entry)
    return entry

def _set_readonly_entry(entry, value):
    try:
        entry._readonly_value_var.set(safe_unicode(value))
        show_path_tail(entry)
    except Exception:
        pass

def _cfg_gds_companion_candidates(cfg_gds_path):
    """Return CFG GDS plus existing same-basename .mcell/.pcell sidecars."""
    if not cfg_gds_path or not os.path.isfile(cfg_gds_path):
        return []
    src_dir = os.path.dirname(cfg_gds_path)
    filename = os.path.basename(cfg_gds_path)
    lower_name = filename.lower()
    if lower_name.endswith('.gds.gz'):
        stem = filename[:-7]
    elif lower_name.endswith('.gds'):
        stem = filename[:-4]
    else:
        stem = os.path.splitext(filename)[0]
    candidates = [cfg_gds_path]
    lower_map = dict([(f.lower(), f) for f in list_dir_safe(src_dir)])
    for extension in ('.mcell', '.pcell'):
        real = lower_map.get((stem + extension).lower())
        if real and os.path.isfile(os.path.join(src_dir, real)):
            candidates.append(os.path.join(src_dir, real))
    return candidates

def open_cfg_gds_to_project_confirmation(cfg_gds_path, block_dir, project_name="", block_name=""):
    cfg_gds_path = resolve_path(cfg_gds_path, base_dir=block_dir)
    if not cfg_gds_path or not os.path.isfile(cfg_gds_path):
        mb.showerror("Copy Error", "CFG GDS file was not found:\n" + safe_unicode(cfg_gds_path or "-"))
        return
    if not block_dir:
        mb.showerror("Copy Error", "Project block directory is not available.")
        return
    destination_dir = os.path.join(block_dir, "gds")
    files_to_copy = _cfg_gds_companion_candidates(cfg_gds_path)
    top = tk.Toplevel(w)
    top.title("Confirm CFG GDS Copy to Project")
    top.geometry("980x420")
    top.transient(w)
    top.bind("<Escape>", lambda event: top.destroy())
    header = tk.Frame(top, bg="#2C3E50", padx=10, pady=8)
    header.pack(fill='x')
    tk.Label(header, text="Review files before copying to Project", bg="#2C3E50", fg="#FFFFFF", font=("Helvetica", 11, "bold"), image=get_icon("copy", "#FFFFFF") or "", compound='left').pack(anchor='w')
    tk.Label(header, text="The GDS file is required. Matching .mcell and .pcell files are included only when present.", bg="#2C3E50", fg="#D5DBDB", font=("Helvetica", 9)).pack(anchor='w', pady=(2, 0))
    info = tk.Frame(top, padx=10, pady=6)
    info.pack(fill='x')
    tk.Label(info, text="Project / Block:", width=16, anchor='w', font=("Helvetica", 9, "bold")).grid(row=0, column=0, sticky='w')
    _readonly_entry(info, (project_name or "-") + " / " + (block_name or "-")).grid(row=0, column=1, sticky='ew', pady=1)
    tk.Label(info, text="Destination:", width=16, anchor='w', font=("Helvetica", 9, "bold")).grid(row=1, column=0, sticky='w')
    _readonly_entry(info, destination_dir).grid(row=1, column=1, sticky='ew', pady=1)
    info.grid_columnconfigure(1, weight=1)
    list_box = tk.LabelFrame(top, text=" Files to Copy ", padx=6, pady=6)
    list_box.pack(fill='both', expand=True, padx=10, pady=4)
    widths = (24, 46, 20, 34)
    for column, heading in enumerate(("File", "Source Path", "Modified Time", "MD5SUM")):
        tk.Label(list_box, text=heading, bg="#34495E", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=4, pady=3).grid(row=0, column=column, sticky='nsew', padx=1, pady=1)
        list_box.grid_columnconfigure(column, weight=(1 if column == 1 else 0), minsize=widths[column] * 7)
    copy_rows = []
    md5_fields = []
    for row_number, source_path in enumerate(files_to_copy, 1):
        copy_rows.append((source_path, os.path.join(destination_dir, os.path.basename(source_path))))
        for column, value in enumerate((os.path.basename(source_path), source_path, format_file_time(source_path), "calculating...")):
            field = _readonly_entry(list_box, value, font=("Courier", 8), bg="#FFFFFF")
            field.grid(row=row_number, column=column, sticky='nsew', padx=1, pady=1)
            if column == 3:
                md5_fields.append((field, source_path))
    def md5_worker():
        for field, src in md5_fields:
            run_on_main(_set_readonly_entry, field, get_file_md5_full(src))
    start_daemon_thread(md5_worker)
    will_overwrite = [dst for src, dst in copy_rows if os.path.exists(dst)]
    note_text = ("Existing destination files will be overwritten: " + ", ".join([os.path.basename(x) for x in will_overwrite])) if will_overwrite else "No destination file currently needs to be overwritten."
    tk.Label(top, text=note_text, fg="#C0392B" if will_overwrite else "#1E8449", font=("Helvetica", 9, "bold"), anchor='w',
             image=get_icon("warn" if will_overwrite else "check", "#C0392B" if will_overwrite else "#1E8449") or "", compound='left').pack(fill='x', padx=12, pady=(2, 4))
    def execute_copy():
        try:
            if not os.path.isdir(destination_dir):
                os.makedirs(destination_dir)
            if not os.access(destination_dir, os.W_OK):
                raise IOError("Destination is not writable: " + destination_dir)
            copied = []
            for source_path, destination_path in copy_rows:
                shutil.copy2(source_path, destination_path)
                copied.append(destination_path)
                log("> Copied CFG GDS project file: " + destination_path)
            top.destroy()
            refresh_verify_mgmt_ui(force=True)
            trigger_block_health_refresh()
            mb.showinfo("Copy Complete", "Copied %d file(s) to Project:\n%s" % (len(copied), "\n".join(copied)))
        except Exception as error:
            mb.showerror("Copy Error", "Unable to copy file(s):\n" + safe_unicode(error), parent=top)
    buttons = tk.Frame(top, padx=10, pady=8)
    buttons.pack(fill='x')
    tk.Button(buttons, text="Copy Files to Project", command=execute_copy, bg="#27AE60", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=10, pady=3).pack(side='left')
    tk.Button(buttons, text="Cancel", command=top.destroy, bg="#7F8C8D", fg="#FFFFFF", font=("Helvetica", 9), padx=10, pady=3).pack(side='right')

def _norm_path(p):
    try:
        return os.path.normcase(os.path.realpath(os.path.abspath(p))) if p else ""
    except Exception:
        return safe_unicode(p).strip()

def _vm_payload(widget, **kwargs):
    """Attach data used by event bindings so in-place refresh can update it."""
    widget._vm_payload = kwargs
    return widget

def _build_verify_mgmt_cards():
    if 'scrollable_frame_vm' not in globals():
        return
    for widget in scrollable_frame_vm.winfo_children():
        widget.destroy()
    p_curr = project_var.get().strip()
    b_curr = block_var.get().strip()
    if not p_curr or not b_curr:
        f_empty = tk.Frame(scrollable_frame_vm, pady=40)
        f_empty.pack(fill='both', expand=True)
        tk.Label(f_empty, text="Please specify Project and Block in the top bar.", font=("Helvetica", 11, "bold"), fg="#7F8C8D", bitmap="info", compound='left').pack(pady=10)
        return
    b = cache_get_block((p_curr, b_curr))
    if b is None:
        f_wait = tk.Frame(scrollable_frame_vm, pady=40)
        f_wait.pack(fill='both', expand=True)
        tk.Label(f_wait, text="Scanning %s / %s ..." % (p_curr, b_curr), font=("Helvetica", 11, "bold"), fg="#2980B9", bitmap="hourglass", compound='left').pack(pady=10)
        return
    update_verify_readme_button_state(b)
    lbl_vm_cell_title.config(text=b_curr + " (" + p_curr + ")")
    folder_list = b.get("folder_statuses", [])
    c_clean = c_fail = c_run = c_err = 0
    for fs in folder_list:
        v = fs.get("veri_res", {})
        tst = fs.get("time_status", "")
        if tst == "ABNORMAL" or fs.get("log_status") == "ABNORMAL" or v.get("status") == "ERROR":
            c_err += 1
        elif tst == "RUNNING":
            c_run += 1
        elif v.get("status") == "FAIL" or v.get("active_errs", 0) > 0:
            c_fail += 1
        elif v.get("status") in ("PASS", "WAIVED"):
            c_clean += 1
    lbl_vm_summary_pills.config(text="PASS %d | DIFF %d | RUN %d | ERR %d" % (c_clean, c_fail, c_run, c_err))
    if c_err > 0:
        lbl_vm_overall_badge.config(text="ERROR", bg="#C0392B", fg="#FFFFFF", image=get_icon("cross", "#FFFFFF") or "", compound='left')
    elif c_fail > 0:
        lbl_vm_overall_badge.config(text="%d Violations" % c_fail, bg=VIOLATION_COLOR, fg="#FFFFFF", image=get_icon("warn", "#FFFFFF") or "", compound='left')
    elif c_run > 0:
        lbl_vm_overall_badge.config(text="RUNNING (%d)" % c_run, bg="#F1C40F", fg="#000000", image=get_icon("clock", "#000000") or "", compound='left')
    elif folder_list and c_clean == len(folder_list):
        lbl_vm_overall_badge.config(text="ALL PASS", bg="#27AE60", fg="#FFFFFF", image=get_icon("check", "#FFFFFF") or "", compound='left')
    elif folder_list:
        lbl_vm_overall_badge.config(text="PARTIAL", bg="#2980B9", fg="#FFFFFF", image="", compound='none')
    else:
        lbl_vm_overall_badge.config(text="NO DATA", bg="#7F8C8D", fg="#FFFFFF", image="", compound='none')
    f_refs = tk.Frame(scrollable_frame_vm, bg="#EAEDED", pady=2, padx=2)
    f_refs.pack(fill='x', padx=4, pady=2)
    f_gds_box = tk.LabelFrame(f_refs, text=" 1. Layout GDS ", font=("Helvetica", 9, "bold"), bg="#FFFFFF", padx=8, pady=4)
    f_gds_box.pack(side='left', fill='both', expand=True, padx=2)
    proj_gds = b.get("proj_gds") or ""
    proj_md5 = b.get("proj_gds_md5", "-")
    p_exists = bool(proj_gds and os.path.isfile(proj_gds))
    cfg_gds = b.get("cfg_gds") or ""
    cfg_md5 = b.get("cfg_gds_md5", "-")
    c_exists = bool(cfg_gds and os.path.isfile(cfg_gds))
    def path_row(parent, title, path, md5, ok):
        r = tk.Frame(parent, bg="#FFFFFF")
        r.pack(fill='x', pady=2)
        row_dir = os.path.dirname(path) if (path and os.path.isfile(path)) else ""
        b_term = tk.Button(r, text="T", command=lambda d=row_dir: open_terminal_at(d), state=("normal" if row_dir else "disabled"),
                           bg="#34495E", fg="#FFFFFF", padx=2, pady=0)
        b_term.pack(side='right', padx=(2, 0))
        ToolTip(b_term, u"開啟終端機於：" + (row_dir or u"(檔案不存在)"))
        tk.Label(r, text=title, width=10, anchor='w', bg="#FFFFFF", font=("Helvetica", 9, "bold"), fg="#2C3E50",
                 image=get_icon("check" if ok else "cross", "#1E8449" if ok else "#C0392B") or "", compound='left').pack(side='left')
        _readonly_entry(r, path or "-", font=("Courier", 8), bg="#FFFFFF").pack(side='left', fill='x', expand=True)
        md5_e = _readonly_entry(r, md5, font=("Courier", 8), bg="#EBF5FB", fg="#2980B9")
        md5_e.config(width=8, justify='center')
        md5_e.pack(side='right', padx=2)
        return r
    path_row(f_gds_box, "Proj GDS:", proj_gds, proj_md5, p_exists)
    r_cgds = path_row(f_gds_box, "CFG GDS:", cfg_gds, cfg_md5, c_exists)
    if proj_md5 not in ("-", "Err") and cfg_md5 not in ("-", "Err"):
        if proj_md5 == cfg_md5:
            m_txt, m_bg = "MATCH", "#27AE60"
        else:
            p_mt = os.path.getmtime(proj_gds) if p_exists else 0
            c_mt = os.path.getmtime(cfg_gds) if c_exists else 0
            m_txt = "DIFF(P>C)" if p_mt > c_mt else ("DIFF(P<C)" if p_mt < c_mt else "DIFF")
            m_bg = "#C0392B"
    elif cfg_gds and not proj_gds:
        m_txt, m_bg = "NOT IN PROJ", VIOLATION_COLOR
    else:
        m_txt, m_bg = "--", "#7F8C8D"
    tk.Label(r_cgds, text=m_txt, bg=m_bg, fg="#FFFFFF", font=("Helvetica", 7, "bold"), padx=4, pady=1).pack(side='right', padx=3)
    r_gds_bot = tk.Frame(f_gds_box, bg="#FFFFFF")
    r_gds_bot.pack(fill='x', pady=(4, 1))
    tk.Label(r_gds_bot, text="Primary: " + (b.get("layout_pri") or "-") + " | Owner: " + (b.get("layout_owner") or "-"), anchor='w', bg="#FFFFFF", font=("Helvetica", 8), fg="#555555").pack(side='left')
    btn_cfg_to_project = tk.Button(r_gds_bot, text="CFG_GDS >>> Project",
        command=lambda cg=cfg_gds, bd=b.get("blk_dir", ""), pn=p_curr, bn=b_curr: open_cfg_gds_to_project_confirmation(cg, bd, pn, bn),
        state=("normal" if c_exists else "disabled"), bg="#8E44AD", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=5, pady=0)
    btn_cfg_to_project.pack(side='right', padx=2)
    decorate_button(btn_cfg_to_project, "copy", False)
    ToolTip(btn_cfg_to_project, "檢視並複製 CFG GDS (含同名 .mcell/.pcell) 到計畫 gds 資料夾")
    f_cdl_box = tk.LabelFrame(f_refs, text=" 2. Source CDL & LVS ", font=("Helvetica", 9, "bold"), bg="#FFFFFF", padx=8, pady=4)
    f_cdl_box.pack(side='left', fill='both', expand=True, padx=2)
    cdl_path = b.get("cdl_path") or ""
    cdl_exists = bool(cdl_path and os.path.isfile(cdl_path))
    path_row(f_cdl_box, "CDL Path:", cdl_path, b.get("cdl_md5", "-"), cdl_exists)
    r_cdl_mid = tk.Frame(f_cdl_box, bg="#FFFFFF")
    r_cdl_mid.pack(fill='x', pady=2)
    lvs_rep = b.get("lvs_rep", {})
    rep_st = lvs_rep.get("status", "NOT_RUN")
    rep_color = {"PASS": "#27AE60", "FAIL": "#C0392B", "ERROR": "#D35400"}.get(rep_st, "#7F8C8D")
    rep_icon = {"PASS": "check", "FAIL": "cross", "ERROR": "warn"}.get(rep_st)
    tk.Label(r_cdl_mid, text="LVS Report:", width=10, anchor='w', bg="#FFFFFF", font=("Helvetica", 9, "bold"), fg="#2C3E50").pack(side='left')
    tk.Label(r_cdl_mid, text=lvs_rep.get("summary", "No Report"), font=("Helvetica", 9, "bold"), fg=rep_color, bg="#FFFFFF", anchor='w',
             image=(get_icon(rep_icon, rep_color) if rep_icon else "") or "", compound='left').pack(side='left')
    r_cdl_bot = tk.Frame(f_cdl_box, bg="#FFFFFF")
    r_cdl_bot.pack(fill='x', pady=(4, 1))
    tk.Label(r_cdl_bot, text="Primary: " + (b.get("cdl_pri") or "-") + " | Owner: " + (b.get("rd_owner") or "-"), anchor='w', bg="#FFFFFF", font=("Helvetica", 8), fg="#555555").pack(side='left')
    f_tbl_box = tk.LabelFrame(scrollable_frame_vm, text=" 3. Verification List ", font=("Helvetica", 10, "bold"), padx=4, pady=4)
    f_tbl_box.pack(fill='x', padx=3, pady=3)
    is_md5_mode = bool(show_vm_md5_var.get() == 1)
    if not folder_list:
        tk.Label(f_tbl_box, text="No verification subdirectories found.", fg="#7F8C8D", pady=12, bitmap="info", compound='left').pack()
        auto_iconize(scrollable_frame_vm)
        return
    tbl_f = tk.Frame(f_tbl_box, bg="#BDC3C7", bd=1, relief="solid")
    tbl_f.pack(fill='x', padx=1, pady=1)
    widths = (62, 84, 100, 84, 100, 100, 140, 66, 170)
    for ci, mw in enumerate(widths):
        tbl_f.grid_columnconfigure(ci, minsize=mw, weight=(1 if ci == 8 else 0))
    headers = ("Category", "Result", "CFG GDS MD5" if is_md5_mode else "CFG GDS Time", "GDS vs CFG", "dvgui_run.cfg", "Log Time", "View", "Function", "Exception Information")
    for ci, title in enumerate(headers):
        hdr = tk.Label(tbl_f, text=title, font=("Helvetica", 9, "bold"), bg="#2C3E50", fg="#FFFFFF", anchor='center', padx=2, pady=3)
        hdr.grid(row=0, column=ci, sticky='nsew', padx=1, pady=1)
        if ci == 2:
            ToolTip(hdr, "點擊下方任一 CFG GDS 作為比較基準；相同顯示灰色，不同顯示紅色")
    selected_norm = _vm_cfg_gds_selected_path or _norm_path(cfg_gds)
    for idx_fs, fs in enumerate(folder_list):
        r_num = idx_fs + 1
        sub_name = fs.get("folder", "")
        cat_u = sub_name.upper()
        sub_p = fs.get("folder_path", "")
        v_res = fs.get("veri_res", {})
        t_st = fs.get("time_status", "")
        tgt_log = fs.get("log_path", "")
        cfg_file = fs.get("cfg_file", "")
        has_cfg = bool(fs.get("has_run_cfg", False) and cfg_file and os.path.isfile(cfg_file))
        has_log = bool(tgt_log and os.path.isfile(tgt_log))
        act_errs = v_res.get("active_errs", 0)
        row_bg = "#F8F9F9" if idx_fs % 2 == 0 else "#FFFFFF"
        is_lvs = sub_name.lower() == "lvs"
        is_jump = sub_name.lower() == "jump"
        if not has_cfg or not has_log:
            result_text, result_bg, r_icon = "MISS", "#7F8C8D", None
        elif t_st == "ABNORMAL" or fs.get("log_status") == "ABNORMAL":
            result_text, result_bg, r_icon = "ERROR", "#C0392B", "cross"
        elif t_st == "RUNNING":
            result_text, result_bg, r_icon = "RUNNING", "#F1C40F", "clock"
        elif v_res.get("status") in ("FAIL", "ERROR") or act_errs > 0:
            result_text, result_bg, r_icon = ("DIFF %d" % max(1, act_errs)), VIOLATION_COLOR, "warn"
        elif v_res.get("status") in ("PASS", "WAIVED"):
            result_text, result_bg, r_icon = ("WAIVED" if v_res.get("status") == "WAIVED" else "PASS"), "#27AE60", "check"
        else:
            result_text, result_bg, r_icon = "NO RESULT", "#7F8C8D", None
        r_fg = "#000000" if result_bg == "#F1C40F" else "#FFFFFF"
        common = dict(font=("Helvetica", 9), bg=row_bg, padx=3, pady=3)
        tk.Label(tbl_f, text=cat_u, font=("Helvetica", 9, "bold"), bg=row_bg, anchor='w', padx=3, pady=2).grid(row=r_num, column=0, sticky='nsew', padx=1, pady=1)
        tk.Label(tbl_f, text=result_text, font=("Helvetica", 9, "bold"), bg=result_bg, fg=r_fg, padx=3, pady=2,
                 image=(get_icon(r_icon, r_fg) if r_icon else "") or "", compound='left').grid(row=r_num, column=1, sticky='nsew', padx=1, pady=1)
        gds_value = fs.get("sub_lp_md5", "-") if is_md5_mode else fs.get("sub_lp_time_str", "-")
        gds_path_for_row = fs.get("layout_path_resolved") or resolve_path(fs.get("layout_path", ""), base_dir=b.get("blk_dir", ""))
        row_norm = _norm_path(gds_path_for_row)
        path_mismatch = bool(selected_norm and row_norm and selected_norm != row_norm)
        lbl_row_gds = tk.Label(tbl_f, text=gds_value or "MISS", anchor='center', cursor="hand2", **common)
        lbl_row_gds.config(fg="#C0392B" if path_mismatch else "#7F8C8D", font=("Helvetica", 9, "bold") if path_mismatch else ("Helvetica", 9))
        lbl_row_gds.grid(row=r_num, column=2, sticky='nsew', padx=1, pady=1)
        _vm_payload(lbl_row_gds, path=gds_path_for_row)
        lbl_row_gds.bind("<Button-1>", lambda e, wdg=lbl_row_gds: select_vm_cfg_gds_baseline(getattr(wdg, "_vm_payload", {}).get("path", "")))
        ToolTip(lbl_row_gds, "GDS: " + safe_unicode(gds_path_for_row or "-") + "\n預設以 LVS CFG 的 LayoutPath 為基準；點擊改用此格為基準。")
        vs_text = fs.get("time_diff_desc", "MISS") if has_cfg and has_log else "MISS"
        vs_upper = safe_unicode(vs_text).strip().upper()
        if vs_upper.startswith("<"):
            vs_fg, vs_icon = "#1E8449", "check"
        elif vs_upper.startswith(">") or vs_upper.startswith("ERR"):
            vs_fg, vs_icon = "#C0392B", "warn"
        elif vs_upper.startswith("RUN"):
            vs_fg, vs_icon = "#D35400", "clock"
        else:
            vs_fg, vs_icon = "#7F8C8D", None
        lbl_vs_time = tk.Label(tbl_f, text=vs_text, font=("Helvetica", 9, "bold"), bg=row_bg, fg=vs_fg, padx=2, pady=2,
                               image=(get_icon(vs_icon, vs_fg) if vs_icon else "") or "", compound='left')
        lbl_vs_time.grid(row=r_num, column=3, sticky='nsew', padx=1, pady=1)
        ToolTip(lbl_vs_time, "綠色 <：CFG 較新，驗證有效；紅色 >：GDS 較新，驗證過期；橘色 RUN：驗證中；灰色 MISS：缺少檔案。")
        tk.Label(tbl_f, text=format_file_time(cfg_file, with_year=False) if has_cfg else "MISS", anchor='center', **common).grid(row=r_num, column=4, sticky='nsew', padx=1, pady=1)
        tk.Label(tbl_f, text=format_file_time(tgt_log, with_year=False) if has_log else "MISS", anchor='center', **common).grid(row=r_num, column=5, sticky='nsew', padx=1, pady=1)
        db_file = v_res.get("file", "")
        f_view = tk.Frame(tbl_f, bg=row_bg, padx=1, pady=1)
        f_view.grid(row=r_num, column=6, sticky='nsew', padx=1, pady=1)
        tk.Button(f_view, text="CFG", command=lambda f=cfg_file: view_file_content(f, "CFG"), state=("normal" if has_cfg else "disabled"), font=("Helvetica", 8, "bold"), padx=2, pady=0).pack(side='left', padx=1)
        tk.Button(f_view, text="LOG", command=lambda f=tgt_log, t=cat_u, bn=b_curr: open_report_viewer(f, t + " LOG Viewer", bn), state=("normal" if has_log else "disabled"), font=("Helvetica", 8, "bold"), padx=2, pady=0).pack(side='left', padx=1)
        db_available = bool(db_file and os.path.isfile(db_file))
        if is_lvs:
            db_cmd = lambda f=db_file, t=cat_u, bn=b_curr: open_report_viewer(f, t + " Report", bn)
        elif is_jump:
            db_cmd = lambda f=db_file, bn=b_curr: open_interactive_rule_viewer("jump", f, bn, True)
        else:
            db_cmd = lambda sn=sub_name, f=db_file, bn=b_curr: open_interactive_rule_viewer(sn, f, bn, False)
        tk.Button(f_view, text="DB", command=db_cmd, state=("normal" if db_available else "disabled"), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=2, pady=0).pack(side='left', padx=1)
        f_func = tk.Frame(tbl_f, bg=row_bg, padx=1, pady=1)
        f_func.grid(row=r_num, column=7, sticky='nsew', padx=1, pady=1)
        tk.Button(f_func, text="T", command=lambda d=sub_p: open_terminal_at(d), state=("normal" if os.path.isdir(sub_p) else "disabled"), bg="#4A7C59", fg="#FFFFFF", padx=2, pady=0).pack(side='left', padx=1)
        tk.Button(f_func, text="Run", command=lambda sn=sub_name: run_single_folder(sn), bg="#E67E22", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=2, pady=0).pack(side='left', padx=1)
        exception_items = []
        if not has_cfg:
            exception_items.append("dvgui_run.cfg MISS")
        if not has_log:
            exception_items.append("%s.log MISS" % sub_name.lower())
        if fs.get("log_status") == "ABNORMAL":
            exception_items.append("LOG ERROR")
        if has_cfg and has_log and act_errs > 0:
            exception_items.append(v_res.get("summary", "DIFF"))
        if v_res.get("summary_mismatch"):
            exception_items.append(v_res["summary_mismatch"])
        if not b.get("gds_is_ok", False):
            exception_items.extend(b.get("gds_issues", []))
        if path_mismatch:
            exception_items.append("LayoutPath differs from baseline")
        ex_text = ", ".join(exception_items[:6]) if exception_items else "-"
        ex_lazy = []
        if t_st == "OUTDATED":
            ex_lazy.append("驗證時間比 GDS 舊 [請再次驗證]")
        if not b.get("gds_is_ok", False):
            ex_lazy.append("計畫 GDS 與 CFG GDS 不相符或缺少 [可用 CFG_GDS >>> Project]")
        if path_mismatch:
            ex_lazy.append("Layout PATH 與基準不同 [請確認]")
        if not has_cfg:
            ex_lazy.append("缺少 dvgui_run.cfg [請重新執行驗證]")
        if not has_log:
            ex_lazy.append("缺少驗證 Log [請確認是否已執行完成]")
        if act_errs > 0:
            ex_lazy.append("驗證結果有差異 [請開啟 DB/Report 查看]")
        if fs.get("log_status") == "ABNORMAL":
            ex_lazy.append("Log 最後出現 ERROR/FATAL，驗證中斷 [請開 LOG 查看]")
        if not ex_lazy:
            ex_lazy.append("目前無需處理的錯誤")
        lbl_exception = tk.Label(tbl_f, text=ex_text, font=("Helvetica", 9), bg=row_bg, fg="#C0392B" if exception_items else "#555555", anchor='w', justify='left', padx=3, pady=2, wraplength=170)
        lbl_exception.grid(row=r_num, column=8, sticky='nsew', padx=1, pady=1)
        ToolTip(lbl_exception, "【錯誤資訊懶人包】\n" + "\n".join(["• " + item for item in ex_lazy]))
    f_batch = tk.Frame(f_tbl_box)
    f_batch.pack(fill='x', pady=(4, 0))
    outdated = [fs.get("folder") for fs in folder_list if fs.get("time_status") in ("OUTDATED", "NOT_RUN")]
    btn_rerun = tk.Button(f_batch, text="Re-run OUTDATED / MISS (%d)" % len(outdated), state=("normal" if outdated else "disabled"),
                          command=lambda items=list(outdated): rerun_folders(items), bg="#D35400", fg="#FFFFFF", font=("Helvetica", 9, "bold"))
    btn_rerun.pack(side='left', padx=2)
    ToolTip(btn_rerun, "一鍵重新執行所有過期 (GDS 比 CFG 新) 或尚未執行的驗證項目")
    tk.Label(f_batch, text="Scanned: " + datetime.datetime.fromtimestamp(b.get("scan_time", time.time())).strftime("%H:%M:%S"), fg="#7F8C8D", image=get_icon("clock", "#7F8C8D") or "", compound='left').pack(side='right', padx=4)
    auto_iconize(scrollable_frame_vm)

def rerun_folders(folders):
    if not folders:
        return
    if not mb.askyesno("Re-run", "Re-run dvgui for:\n" + ", ".join(folders) + "\n\n(dvgui.cfg is kept; only dvgui is launched)"):
        return
    d_str = de_var.get().strip()
    begin_dvgui_batch()
    for fn in folders:
        p = os.path.join(d_str, fn)
        if os.path.isdir(p):
            launch_dvgui_process(p)
    end_dvgui_batch()
    w.after(500, trigger_block_health_refresh)

_verify_render_key = None
_verify_render_busy = False

def _verify_widget_tree_compatible(old_parent, new_parent):
    try:
        old_children = old_parent.winfo_children()
        new_children = new_parent.winfo_children()
        if len(old_children) != len(new_children):
            return False
        for old_w, new_w in zip(old_children, new_children):
            if old_w.winfo_class() != new_w.winfo_class():
                return False
            if not _verify_widget_tree_compatible(old_w, new_w):
                return False
        return True
    except Exception:
        return False

_COPY_OPTIONS = ('text', 'background', 'foreground', 'activebackground', 'activeforeground',
                 'disabledforeground', 'state', 'relief', 'anchor', 'justify', 'font', 'cursor',
                 'selectcolor', 'image', 'compound', 'command', 'bitmap')

def _copy_verify_widget_values(old_parent, new_parent):
    """Copy display options, commands, tooltips and payloads in place."""
    for old_w, new_w in zip(old_parent.winfo_children(), new_parent.winfo_children()):
        for option in _COPY_OPTIONS:
            try:
                new_value = new_w.cget(option)
                if str(old_w.cget(option)) != str(new_value):
                    if option == 'command':
                        # Re-bind the Python callable of the new widget.
                        old_w.configure(command=getattr(new_w, '_cmd_ref', None) or new_value)
                    else:
                        old_w.configure(**{option: new_value})
            except Exception:
                pass
        try:
            if old_w.winfo_class() == 'Entry':
                _set_readonly_entry(old_w, new_w.get())
        except Exception:
            pass
        new_tip = getattr(new_w, '_tip', None)
        old_tip = getattr(old_w, '_tip', None)
        if new_tip is not None:
            if old_tip is not None:
                old_tip.text = new_tip.text
            else:
                ToolTip(old_w, new_tip.text)
        if hasattr(new_w, '_vm_payload'):
            old_w._vm_payload = new_w._vm_payload
        _copy_verify_widget_values(old_w, new_w)

def render_verify_mgmt_cards(force_rebuild=False):
    """Rebuild on structure change; otherwise update widgets in place to avoid flicker."""
    global scrollable_frame_vm, _verify_render_key, _verify_render_busy
    if _verify_render_busy or 'scrollable_frame_vm' not in globals():
        return
    live_frame = scrollable_frame_vm
    try:
        if not live_frame.winfo_exists():
            return
    except Exception:
        return
    cached = cache_get_block((project_var.get().strip(), block_var.get().strip()))
    current_key = (project_var.get().strip(), block_var.get().strip(), show_vm_md5_var.get(),
                   cached is not None, _vm_cfg_gds_selected_path)
    if force_rebuild or not live_frame.winfo_children() or current_key != _verify_render_key:
        _verify_render_busy = True
        try:
            _build_verify_mgmt_cards()
            _verify_render_key = current_key
        finally:
            _verify_render_busy = False
        return
    staging = tk.Frame(live_frame.master)
    _verify_render_busy = True
    try:
        scrollable_frame_vm = staging
        _build_verify_mgmt_cards()
    finally:
        scrollable_frame_vm = live_frame
        _verify_render_busy = False
    try:
        if _verify_widget_tree_compatible(live_frame, staging):
            _copy_verify_widget_values(live_frame, staging)
        else:
            _verify_render_busy = True
            try:
                _build_verify_mgmt_cards()
                _verify_render_key = current_key
            finally:
                _verify_render_busy = False
    finally:
        try:
            staging.destroy()
        except Exception:
            pass

_auto_time_block_key = ""
_auto_time_cfg_path = ""
_auto_time_cfg_mtime = 0
_auto_time_correction_seconds = 0
_auto_time_correction_text = "+00:00:00"
_auto_time_initialized = False

def update_auto_time_label():
    try:
        text = ("  Time fix: " + _auto_time_correction_text) if _auto_time_initialized else "  Time fix: auto"
        lbl_auto_time_correction.config(text=text, fg="#8A8A8A")
    except Exception:
        pass

def find_latest_block_run_cfg():
    target_dir, blk_name, proj_name = get_current_active_block_context()
    newest_path = ""
    newest_mtime = -1
    if target_dir and os.path.isdir(target_dir):
        for child in list_dir_safe(target_dir):
            cfg_path = os.path.join(target_dir, child, "dvgui_run.cfg")
            if os.path.isfile(cfg_path):
                cfg_mtime = os.path.getmtime(cfg_path)
                if cfg_mtime > newest_mtime:
                    newest_mtime = cfg_mtime
                    newest_path = cfg_path
    return newest_path, newest_mtime

def measure_server_clock_offset(probe_dir):
    """Touch a temp file in probe_dir and compare its mtime with the local
    clock. Gives an exact server-vs-local offset without waiting for a run."""
    if not probe_dir or not os.path.isdir(probe_dir) or not os.access(probe_dir, os.W_OK):
        return None
    probe = os.path.join(probe_dir, ".dvgui_clock_probe_%d" % os.getpid())
    try:
        t0 = time.time()
        f = open(probe, 'w')
        f.write("x")
        f.close()
        t1 = time.time()
        mt = os.path.getmtime(probe)
        os.remove(probe)
        return mt - (t0 + t1) / 2.0
    except Exception:
        try:
            os.remove(probe)
        except Exception:
            pass
        return None

def _compute_auto_time_inputs():
    target_dir, blk_name, proj_name = get_current_active_block_context()
    cfg_path, cfg_mtime = find_latest_block_run_cfg()
    return target_dir, blk_name, proj_name, cfg_path, cfg_mtime

def update_auto_time_correction_from_cfg(force=False, precomputed=None):
    if precomputed is None:
        run_in_background(capture_ui_snapshot(), _compute_auto_time_inputs,
                          lambda res: res and update_auto_time_correction_from_cfg(force, res))
        return False
    global _auto_time_block_key, _auto_time_cfg_path, _auto_time_cfg_mtime
    global _auto_time_correction_seconds, _auto_time_correction_text, _auto_time_initialized
    target_dir, blk_name, proj_name, cfg_path, cfg_mtime = precomputed
    block_key = safe_unicode(proj_name) + "/" + safe_unicode(blk_name)
    if block_key != _auto_time_block_key:
        _auto_time_block_key = block_key
        _auto_time_cfg_path = cfg_path or ""
        _auto_time_cfg_mtime = cfg_mtime if cfg_mtime >= 0 else 0
        update_auto_time_label()
        return False
    if not cfg_path or cfg_mtime < 0:
        update_auto_time_label()
        return False
    changed = bool(force or cfg_mtime > (_auto_time_cfg_mtime + 0.0001) or (cfg_path != _auto_time_cfg_path and cfg_mtime > _auto_time_cfg_mtime))
    if changed:
        _auto_time_cfg_path = cfg_path
        _auto_time_cfg_mtime = cfg_mtime
        _auto_time_correction_seconds = cfg_mtime - time.time()
        _auto_time_correction_text = format_time_correction(_auto_time_correction_seconds)
        _auto_time_initialized = True
        try:
            vm_time_correction_var.set(_auto_time_correction_text)
        except Exception:
            pass
        log("> Auto time baseline updated from %s: %s" % (cfg_path, _auto_time_correction_text))
        update_auto_time_label()
        return True
    update_auto_time_label()
    return False

# ---- Auto Load into the dvgui window itself (Tk "send") -------------------
# dvgui is a Tk program on the same X display.  Tk lets one Tk program run
# Tcl in another one ("send"), so once a new dvgui window appears we press
# its Load button for the user and answer its file dialog with
# dvgui_run.cfg (or dvgui.cfg) of that dvgui's working directory.
_dvgui_known_interps = set()
_dvgui_watch = {"until": 0.0, "running": False}

_DVGUI_FIND_TCL = r"""
proc __dvt_find {w} {
    foreach c [winfo children $w] {
        if {[winfo class $c] == "Button"} {
            if {[catch {$c cget -text} t] == 0 && [string match -nocase "load*" [string trim $t]]} {return $c}
        }
        set r [__dvt_find $c]
        if {$r != ""} {return $r}
    }
    return ""
}
set __dvt_t [wm title .]
foreach __dvt_c [winfo children .] {
    if {[winfo toplevel $__dvt_c] == $__dvt_c} {append __dvt_t " | " [wm title $__dvt_c]}
}
set __dvt_b [__dvt_find .]
set __dvt_cmd ""
if {$__dvt_b != ""} {catch {set __dvt_cmd [$__dvt_b cget -command]}}
list [pwd] $__dvt_t $__dvt_b $__dvt_cmd
"""

_DVGUI_LOAD_TCL = r"""
set ::__dvt_file {%s}
if {[info commands tk_getOpenFile] == ""} {catch {auto_load tk_getOpenFile}}
if {[info commands __dvt_orig_open] == "" && [info commands tk_getOpenFile] != ""} {
    rename tk_getOpenFile __dvt_orig_open
    proc tk_getOpenFile {args} {
        rename tk_getOpenFile {}
        rename __dvt_orig_open tk_getOpenFile
        return $::__dvt_file
    }
}
catch {%s invoke}
if {[info commands __dvt_orig_open] != ""} {
    rename tk_getOpenFile {}
    rename __dvt_orig_open tk_getOpenFile
}
"""

def _tk_interps():
    try:
        return set(w.tk.splitlist(w.tk.call("winfo", "interps")))
    except Exception:
        return set()

def _dvgui_watch_begin():
    if ui_val("auto_load_cfg_var") in ("", "0"):
        return
    if not _dvgui_watch["running"]:
        _dvgui_known_interps.update(_tk_interps())
    _dvgui_watch["until"] = time.time() + 45
    if not _dvgui_watch["running"]:
        _dvgui_watch["running"] = True
        w.after(700, _dvgui_watch_tick)

# ---- Tool settings (~/.dvgui_tool/settings.json) ----------------------------
TOOL_SETTINGS_DEFAULT = {
    "open_mode": "parallel",      # parallel | seq (open -> Load -> (Run) -> next)
    "prefer_newer_cfg": False,    # use dvgui.cfg when it is newer than dvgui_run.cfg
    "load_delay_ms": 400,         # wait after dvgui's main window before pressing Load
    "trigger_ms": 1000,           # how often dvgui checks the play button
    "dvgui_cmd": "dvgui",         # command that starts dvgui
    "x_fallback": True,           # simulate mouse/keyboard when the Perl hook is not available
    "auto_load": 1,
    "auto_run": 0,
    "settings_ver": 2,
}
TOOL_SETTINGS = dict(TOOL_SETTINGS_DEFAULT)

def _settings_file():
    return os.path.join(os.path.expanduser("~"), ".dvgui_tool", "settings.json")

def load_tool_settings():
    try:
        if json is not None and os.path.isfile(_settings_file()):
            fh = open(_settings_file(), "r")
            try:
                data = json.load(fh)
            finally:
                fh.close()
            old = data.get("settings_ver", 1) != TOOL_SETTINGS_DEFAULT["settings_ver"]
            for k, v in data.items():
                if k in TOOL_SETTINGS_DEFAULT and k != "settings_ver":
                    if isinstance(v, type(u"")):
                        v = v.strip()
                    TOOL_SETTINGS[k] = v
            if old:
                # settings from an older tool version: speed values go back to the safe defaults
                TOOL_SETTINGS["load_delay_ms"] = TOOL_SETTINGS_DEFAULT["load_delay_ms"]
                TOOL_SETTINGS["trigger_ms"] = TOOL_SETTINGS_DEFAULT["trigger_ms"]
    except Exception:
        pass

def save_tool_settings():
    try:
        d = os.path.dirname(_settings_file())
        if not os.path.isdir(d):
            os.makedirs(d)
        fh = open(_settings_file(), "w")
        try:
            json.dump(TOOL_SETTINGS, fh, indent=1, sort_keys=True)
        finally:
            fh.close()
        return True
    except Exception as e:
        log("> Save settings error: " + safe_unicode(e))
        return False

def setting(key):
    return TOOL_SETTINGS.get(key, TOOL_SETTINGS_DEFAULT.get(key))

def _setting_int(key, lo, hi):
    try:
        return max(lo, min(hi, int(setting(key))))
    except Exception:
        return TOOL_SETTINGS_DEFAULT[key]

def dvgui_cmd():
    import shlex
    raw = setting("dvgui_cmd") or "dvgui"
    try:
        if str is bytes and isinstance(raw, type(u"")):
            raw = raw.encode("utf-8")   # shlex on Python 2.6 cannot split unicode
        parts = [p for p in shlex.split(raw) if p]
    except Exception:
        parts = []
    if not parts:
        parts = ["dvgui"]
    if str is bytes:
        parts = [p if isinstance(p, bytes) else p.encode("utf-8") for p in parts]
    return parts

load_tool_settings()

def _dvgui_pick_cfg(d):
    if setting("prefer_newer_cfg"):
        run_cfg, std_cfg = os.path.join(d, "dvgui_run.cfg"), os.path.join(d, "dvgui.cfg")
        try:
            if (os.path.isfile(run_cfg) and os.path.getsize(run_cfg) > 0 and os.path.isfile(std_cfg)
                    and os.path.getsize(std_cfg) > 0 and os.path.getmtime(std_cfg) > os.path.getmtime(run_cfg)):
                return std_cfg
        except Exception:
            pass
    for name in ("dvgui_run.cfg", "dvgui.cfg"):
        f = os.path.join(d, name)
        try:
            if os.path.isfile(f) and os.path.getsize(f) > 0:
                return f
        except Exception:
            pass
    return ""

def _dvgui_watch_tick():
    try:
        me = safe_unicode(w.tk.call("tk", "appname"))
    except Exception:
        me = ""
    for name in sorted(_tk_interps() - _dvgui_known_interps):
        if name == me:
            _dvgui_known_interps.add(name)
            continue
        try:
            info = w.tk.splitlist(w.tk.call("send", name, _DVGUI_FIND_TCL))
        except Exception as e:
            msg = safe_unicode(e)
            if "insecure" in msg.lower():
                _dvgui_known_interps.add(name)
                log("> Auto Load CFG: X server refuses Tk send (xhost +), and dvgui is %s - please press Load yourself."
                    % dvgui_script_info()[2])
            continue  # window may still be starting: try again next tick
        cwd, title, btn, cmd = [safe_unicode(x) for x in (list(info) + ["", "", "", ""])[:4]]
        if not re.search(r"dvgui|verification", title, re.I):
            _dvgui_known_interps.add(name)
            continue
        if not btn:
            continue  # widgets not built yet
        _dvgui_known_interps.add(name)
        cfg = _dvgui_pick_cfg(cwd)
        if not cfg:
            log("> Auto Load CFG: no dvgui_run.cfg / dvgui.cfg in " + cwd)
            continue
        try:
            w.tk.call("send", "-async", name, _DVGUI_LOAD_TCL % (cfg.replace("}", ""), btn))
            log("> Auto Load CFG into dvgui [%s]: %s   (Load = %s %s)" % (name, cfg, btn, cmd))
        except Exception as e:
            log("> Auto Load CFG failed (%s): %s  (Load command: %s)" % (name, safe_unicode(e), cmd))
    if time.time() < _dvgui_watch["until"]:
        w.after(700, _dvgui_watch_tick)
    else:
        _dvgui_watch["running"] = False

_DVGUI_WRAP_TCL = r"""
# generated by GUI OPEN TOOL: run dvgui, then press its Load button once
catch {file delete [info script]}
set ::argv0 {%(script)s}
set ::argv {}
set ::argc 0
proc __dvt_find {w} {
    foreach c [winfo children $w] {
        if {[winfo class $c] == "Button"} {
            if {[catch {$c cget -text} t] == 0 && [string match -nocase "load*" [string trim $t]]} {return $c}
        }
        set r [__dvt_find $c]
        if {$r != ""} {return $r}
    }
    return ""
}
proc __dvt_autoload {n} {
    if {[catch {set b [__dvt_find .]}]} {set b ""}
    if {$b == ""} {
        if {$n < 120} {after 250 [list __dvt_autoload [expr {$n + 1}]]}
        return
    }
    set f ""
    foreach x {dvgui_run.cfg dvgui.cfg} {
        if {[file isfile $x] && [file size $x] > 0} {set f [file join [pwd] $x]; break}
    }
    if {$f == ""} {return}
    set ::__dvt_file $f
    if {[info commands tk_getOpenFile] == ""} {catch {auto_load tk_getOpenFile}}
    if {[info commands __dvt_orig_open] == "" && [info commands tk_getOpenFile] != ""} {
        rename tk_getOpenFile __dvt_orig_open
        proc tk_getOpenFile {args} {
            rename tk_getOpenFile {}
            rename __dvt_orig_open tk_getOpenFile
            return $::__dvt_file
        }
    }
    catch {$b invoke}
    if {[info commands __dvt_orig_open] != ""} {
        rename tk_getOpenFile {}
        rename __dvt_orig_open tk_getOpenFile
    }
}
after 500 {__dvt_autoload 0}
source {%(script)s}
"""

_dvgui_kind_cache = {}

def _which(name):
    for d in os.environ.get("PATH", "").split(os.pathsep):
        f = os.path.join(d, name)
        if d and os.path.isfile(f) and os.access(f, os.X_OK):
            return f
    return ""

def dvgui_script_info():
    """Find what 'dvgui' is. Returns (script_path, tcl_interpreter or '', description)."""
    first = dvgui_cmd()[0]
    exe = first if os.path.isabs(first) else _which(first)
    if not exe:
        return "", "", "dvgui not found in PATH"
    exe = os.path.realpath(exe)
    if exe in _dvgui_kind_cache:
        return _dvgui_kind_cache[exe]
    head = []
    try:
        fh = open(exe, "rb")
        try:
            raw = fh.read(4096)
        finally:
            fh.close()
        if b"\0" in raw:
            res = (exe, "", "binary program")
            _dvgui_kind_cache[exe] = res
            return res
        head = raw.decode("latin-1").splitlines()[:40]
    except Exception as e:
        return exe, "", "cannot read: " + safe_unicode(e)
    interp = ""
    tcl_re = re.compile(r"(\S*(?:wish|tixwish|tclsh|expectk)[\w.]*)")
    if head and head[0].startswith("#!"):
        m = tcl_re.search(head[0])
        if m:
            interp = m.group(1)
    if not interp:
        for line in head[1:]:
            m = re.match(r"\s*exec\s+" + tcl_re.pattern + r"\s+\"?\$0", line)
            if m:
                interp = m.group(1)
                break
    if not interp:
        # shell wrapper such as:  wish /eda/.../dvgui.tcl $*
        for line in head:
            m = re.search(tcl_re.pattern + r"\s+['\"]?(/[^\s'\"]+)", line)
            if m and os.path.isfile(m.group(2)):
                interp, exe = m.group(1), m.group(2)
                break
    if interp and not os.path.isabs(interp):
        interp = _which(interp) or ""
    desc = "Tcl/Tk script via " + interp if interp else ("script: " + (head[0][:80] if head else "?"))
    res = (exe, interp, desc)
    _dvgui_kind_cache[exe] = res
    return res

def _dvgui_wrapper_cmd(work_dir):
    """Command that starts dvgui and auto-presses its Load, or None."""
    if ui_val("auto_load_cfg_var") in ("", "0"):
        return None
    if not _dvgui_pick_cfg(work_dir):
        return None
    script, interp, desc = dvgui_script_info()
    if not interp:
        return None
    try:
        import tempfile
        fd, wrap = tempfile.mkstemp(prefix="dvgui_autoload_", suffix=".tcl")
        os.write(fd, (_DVGUI_WRAP_TCL % {"script": script.replace("}", "")}).encode("utf-8"))
        os.close(fd)
    except Exception as e:
        log("> Auto Load CFG: cannot write wrapper: " + safe_unicode(e))
        return None
    def _cleanup():
        try:
            if os.path.exists(wrap):
                os.remove(wrap)
        except Exception:
            pass
    run_on_main(lambda: w.after(60000, _cleanup))
    return [interp, wrap]

# ---- X11 automation (ctypes, no Tk send): press dvgui's Load, type cfg path ----

class _XWinAttr(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border_width", ctypes.c_int), ("depth", ctypes.c_int), ("visual", ctypes.c_void_p),
                ("root", ctypes.c_ulong), ("class_", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int), ("backing_planes", ctypes.c_ulong),
                ("backing_pixel", ctypes.c_ulong), ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong),
                ("map_installed", ctypes.c_int), ("map_state", ctypes.c_int), ("all_event_masks", ctypes.c_long),
                ("your_event_mask", ctypes.c_long), ("do_not_propagate_mask", ctypes.c_long),
                ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p)]

class _XInputEv(ctypes.Structure):
    # common layout of XKeyEvent / XButtonEvent / XCrossingEvent (first fields)
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("root", ctypes.c_ulong),
                ("subwindow", ctypes.c_ulong), ("time", ctypes.c_ulong), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("x_root", ctypes.c_int), ("y_root", ctypes.c_int), ("a", ctypes.c_uint), ("b", ctypes.c_uint),
                ("c", ctypes.c_int), ("d", ctypes.c_int), ("e", ctypes.c_uint)]

class _XEvent(ctypes.Union):
    _fields_ = [("ev", _XInputEv), ("pad", ctypes.c_long * 24)]

_X_ERR_HANDLER_T = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

class XAuto(object):
    KeyPress, KeyRelease, ButtonPress, ButtonRelease, EnterNotify = 2, 3, 4, 5, 7

    def __init__(self):
        self.ok = False
        self.x = self.xt = None
        try:
            name = ctypes.util.find_library("X11") or "libX11.so.6"
            x = ctypes.CDLL(name)
        except Exception:
            return
        self.x = x
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                                 ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)]
        x.XFree.argtypes = [ctypes.c_void_p]
        x.XFetchName.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p)]
        x.XGetWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_XWinAttr)]
        x.XTranslateCoordinates.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong)]
        x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.POINTER(_XEvent)]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x.XStringToKeysym.restype = ctypes.c_ulong
        x.XStringToKeysym.argtypes = [ctypes.c_char_p]
        x.XKeysymToKeycode.restype = ctypes.c_ubyte
        x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XKeycodeToKeysym.restype = ctypes.c_ulong
        x.XKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int]
        x.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        x.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XSetErrorHandler.restype = ctypes.c_void_p
        x.XSetErrorHandler.argtypes = [ctypes.c_void_p]
        self.d = x.XOpenDisplay(None)
        if not self.d:
            return
        self.root = x.XDefaultRootWindow(self.d)
        # Ignore X errors on OUR connection only (windows may vanish); chain the rest to Tk's handler.
        me = self
        prev = [None]
        def handler(disp, ev):
            if disp == me.d or not prev[0]:
                return 0
            return prev[0](disp, ev)
        self._handler = _X_ERR_HANDLER_T(handler)
        old = x.XSetErrorHandler(ctypes.cast(self._handler, ctypes.c_void_p))
        if old:
            prev[0] = _X_ERR_HANDLER_T(old)
        try:
            xt = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")
            xt.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
            xt.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
            xt.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
            xt.XTestQueryExtension.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_int)] * 4
            a, b, c, e = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
            if xt.XTestQueryExtension(self.d, ctypes.byref(a), ctypes.byref(b), ctypes.byref(c), ctypes.byref(e)):
                self.xt = xt
        except Exception:
            self.xt = None
        self.ok = True

    # -- window tree --
    def children(self, win):
        r, p = ctypes.c_ulong(), ctypes.c_ulong()
        ch = ctypes.POINTER(ctypes.c_ulong)()
        n = ctypes.c_uint()
        if not self.x.XQueryTree(self.d, win, ctypes.byref(r), ctypes.byref(p), ctypes.byref(ch), ctypes.byref(n)):
            return []
        out = [ch[i] for i in range(n.value)]
        if ch:
            self.x.XFree(ch)
        return out

    def name(self, win):
        p = ctypes.c_void_p()
        if self.x.XFetchName(self.d, win, ctypes.byref(p)) and p.value:
            s = ctypes.string_at(p.value)
            self.x.XFree(p)
            try:
                return s.decode("utf-8", "replace")
            except Exception:
                return s
        return ""

    def attrs(self, win):
        a = _XWinAttr()
        if not self.x.XGetWindowAttributes(self.d, win, ctypes.byref(a)):
            return None
        return a

    def titled_windows(self):
        """{window: title} for client windows (searched under WM frames too)."""
        out = {}
        def walk(win, depth):
            for c in self.children(win):
                t = self.name(c)
                if t:
                    out[c] = t
                elif depth < 3:
                    walk(c, depth + 1)
        walk(self.root, 0)
        return out

    def root_xy(self, win, x, y):
        rx, ry = ctypes.c_int(), ctypes.c_int()
        ch = ctypes.c_ulong()
        self.x.XTranslateCoordinates(self.d, win, self.root, x, y, ctypes.byref(rx), ctypes.byref(ry), ctypes.byref(ch))
        return rx.value, ry.value

    def find_button_row(self, top, index=1, count=4):
        """Find a row of `count` same-size sibling widgets (e.g. Save Load Run Stop); return widget #index."""
        best = None
        stack = [top]
        while stack:
            win = stack.pop()
            kids = []
            for c in self.children(win):
                a = self.attrs(c)
                if a is None or a.map_state != 2:
                    continue
                kids.append((c, a))
                stack.append(c)
            rows = {}
            for c, a in kids:
                if 16 <= a.height <= 60 and 25 <= a.width <= 250:
                    rows.setdefault(a.y // 6, []).append((a.x, c, a))
            for key, row in rows.items():
                if len(row) == count:
                    row.sort()
                    ry = self.root_xy(row[0][1], 0, 0)[1]
                    if best is None or ry > best[0]:
                        best = (ry, row[index][1], row[index][2])
        return best and (best[1], best[2])

    # -- input --
    def _send(self, win, etype, x, y, a, b=0, c=1, d=0, mask=0):
        ev = _XEvent()
        e = ev.ev
        e.type, e.send_event, e.display, e.window, e.root = etype, 1, self.d, win, self.root
        e.subwindow, e.time, e.x, e.y = 0, 0, x, y
        e.x_root, e.y_root = self.root_xy(win, x, y)
        if etype == self.EnterNotify:
            # mode, detail, same_screen, focus, state
            e.a, e.b, e.c, e.d, e.e = 0, 0, 1, 1, 0
        else:
            e.a, e.b, e.c = a, b, c       # state, button/keycode, same_screen
        self.x.XSendEvent(self.d, win, 0, mask, ctypes.byref(ev))

    def click(self, win, w, h, use_xtest=False):
        cx, cy = w // 2, h // 2
        if use_xtest and self.xt:
            rx, ry = self.root_xy(win, cx, cy)
            self.xt.XTestFakeMotionEvent(self.d, -1, rx, ry, 0)
            self.xt.XTestFakeButtonEvent(self.d, 1, 1, 30)
            self.xt.XTestFakeButtonEvent(self.d, 1, 0, 60)
        else:
            self._send(win, self.EnterNotify, cx, cy, 0)
            self._send(win, self.ButtonPress, cx, cy, 0, 1)
            self._send(win, self.ButtonRelease, cx, cy, 0x100, 1)
        self.x.XFlush(self.d)

    _KEYSYM = {"/": "slash", ".": "period", "_": "underscore", "-": "minus", " ": "space", "+": "plus",
               "~": "asciitilde", ",": "comma", "@": "at", "#": "numbersign", "=": "equal", ":": "colon",
               "%": "percent", "\n": "Return"}

    def _code(self, ch):
        sym = self.x.XStringToKeysym((self._KEYSYM.get(ch, ch)).encode("ascii"))
        if not sym:
            return 0, False
        code = self.x.XKeysymToKeycode(self.d, sym)
        if not code:
            return 0, False
        shift = self.x.XKeycodeToKeysym(self.d, code, 0) != sym
        return code, shift

    def focus(self, win):
        self.x.XRaiseWindow(self.d, win)
        self.x.XSetInputFocus(self.d, win, 2, 0)
        self.x.XSync(self.d, 0)

    def type_text(self, win, text, select_all=True):
        shift_code = self.x.XKeysymToKeycode(self.d, self.x.XStringToKeysym(b"Shift_L"))
        ctrl_code = self.x.XKeysymToKeycode(self.d, self.x.XStringToKeysym(b"Control_L"))
        seq = []
        if select_all:
            seq.append(("/", 4))       # Control-/ = select all in a Tk entry
        for ch in text:
            seq.append((ch, None))
        for ch, mods in seq:
            code, shift = self._code(ch)
            if not code:
                continue
            state = mods if mods is not None else (1 if shift else 0)
            if self.xt:
                if state & 4:
                    self.xt.XTestFakeKeyEvent(self.d, ctrl_code, 1, 0)
                if state & 1:
                    self.xt.XTestFakeKeyEvent(self.d, shift_code, 1, 0)
                self.xt.XTestFakeKeyEvent(self.d, code, 1, 0)
                self.xt.XTestFakeKeyEvent(self.d, code, 0, 0)
                if state & 1:
                    self.xt.XTestFakeKeyEvent(self.d, shift_code, 0, 0)
                if state & 4:
                    self.xt.XTestFakeKeyEvent(self.d, ctrl_code, 0, 0)
            else:
                self._send(win, self.KeyPress, 1, 1, state, code)
                self._send(win, self.KeyRelease, 1, 1, state, code)
        self.x.XFlush(self.d)

_xauto = [None]

def get_xauto():
    if _xauto[0] is None:
        try:
            _xauto[0] = XAuto()
        except Exception:
            _xauto[0] = False
    return _xauto[0] if _xauto[0] and _xauto[0].ok else None

# ---- Perl/Tk dvgui (/eda/.../dvgui_sge.pl): auto Load from inside -------------
# The site wrapper starts dvgui with perl.  Perl reads extra switches from the
# PERL5OPT environment variable, so we let it load the small module below; it
# waits for the main window, presses its Load button once and answers the file
# dialog with dvgui_run.cfg (else dvgui.cfg) of the working directory.
_DVGUI_PERL_MODULE = r"""package dvgui_autoload;
# generated by GUI OPEN TOOL - safe to delete
use strict;
BEGIN { delete $ENV{PERL5OPT}; }
my $DIR = '%(dir)s';
my $done = 0;
my $LOAD = delete $ENV{DVGUI_TOOL_LOAD};
$LOAD = 1 unless defined $LOAD;
my $AUTORUN = delete $ENV{DVGUI_TOOL_AUTORUN} || 0;
my $BATCH = delete $ENV{DVGUI_TOOL_BATCH} || '';
my $TOKEN = delete $ENV{DVGUI_TOOL_TOKEN} || '';
$TOKEN =~ s/[^\w.-]//g;
my $CFG = delete $ENV{DVGUI_TOOL_CFG} || '';
my $DELAY = delete $ENV{DVGUI_TOOL_LOAD_DELAY};
$DELAY = 400 unless defined $DELAY && $DELAY =~ /^\d+$/;
$DELAY = 50 if $DELAY < 50;
my $TRIG = delete $ENV{DVGUI_TOOL_TRIG_MS};
$TRIG = 1000 unless defined $TRIG && $TRIG =~ /^\d+$/;
$TRIG = 200 if $TRIG < 200;
my $trig_seen = '';
sub _log {
    my $m = shift;
    my $cwd = eval { require Cwd; Cwd::getcwd() } || '?';
    if (open(my $o, '>>', "$DIR/autoload.log")) {
        my $t = eval { require Time::HiRes; Time::HiRes::time() } || time();
        my $ms = sprintf("%%03d", int(($t - int($t)) * 1000));
        print $o scalar(localtime(int($t))) . " pid=$$ tok=$TOKEN cwd=$cwd : [" . ($ms) . "ms] $m\n";
        close $o;
    }
}
_log("module loaded by $0");
sub _cfg {
    return $CFG if $CFG && -f $CFG && -s $CFG;
    require Cwd;
    my $d = Cwd::getcwd();
    foreach my $n ('dvgui_run.cfg', 'dvgui.cfg') {
        my $p = "$d/$n";
        return $p if -f $p && -s $p;
    }
    return '';
}
sub _find_btn {
    my ($w, $re) = @_;
    my @k = eval { $w->children };
    foreach my $c (@k) {
        if (eval { $c->isa('Tk::Button') }) {
            my $t = eval { $c->cget('-text') };
            return $c if defined $t && $t =~ $re;
        }
        my $r = _find_btn($c, $re);
        return $r if $r;
    }
    return undef;
}
sub _find { return _find_btn($_[0], qr/^\s*load\b/i); }
sub _press_run {
    my ($mw, $why) = @_;
    my $b = _find_btn($mw, qr/^\s*run\b/i);
    unless ($b) { _log("Run button not found"); return; }
    if (eval { $b->invoke; 1 }) { _log("Run pressed ($why)"); }
    else { _log("Run failed: $@"); }
}
sub _read_trig {
    my $c = '';
    if ($BATCH && open(my $i, '<', "$DIR/run_$BATCH")) { $c = <$i>; close $i; }
    $c = '' unless defined $c;
    chomp $c;
    return $c;
}
sub _check_trigger {
    my $mw = shift;
    my $c = _read_trig();
    if ($c ne '' && $c ne $trig_seen) {
        $trig_seen = $c;
        _press_run($mw, 'tool play button');
    }
}
sub _mark {
    my $f = shift;
    require Cwd;
    (my $k = Cwd::getcwd()) =~ s{/}{%%}g;
    if (open(my $o, '>', "$DIR/done_$k")) { print $o $f; close $o; }
    if ($TOKEN && open(my $o2, '>', "$DIR/done_tok_$TOKEN")) { print $o2 $f; close $o2; }
}
sub _count {
    my $w = shift;
    my $c = 1;
    foreach my $k (eval { $w->children }) { $c += _count($k); }
    return $c;
}
sub _autoload {
    my ($mw, $n, $last, $tries) = @_;
    $last = -1 unless defined $last;
    $tries = 0 unless defined $tries;
    my $b = _find($mw);
    unless ($b) {
        if ($n < 150) { $mw->after(200, sub { eval { _autoload($mw, $n + 1, -1, $tries) } }); }
        else { _log("Load button not found"); }
        return;
    }
    # wait until dvgui has finished building its window (shown, widget count stable)
    my $cnt = _count($mw);
    my $shown = (eval { $b->viewable } || eval { $mw->viewable }) ? 1 : 0;
    if ($n < 150 && (!$shown || $cnt != $last)) {
        $mw->after(150, sub { eval { _autoload($mw, $n + 1, $cnt, $tries) } });
        return;
    }
    my $f = _cfg();
    unless ($f) { _log("no dvgui_run.cfg / dvgui.cfg here"); return; }
    _log("pressing Load with $f");
    my $ret = sub { return $f };
    no strict 'refs';
    no warnings;
    local *Tk::Widget::getOpenFile = $ret;
    local *Tk::getOpenFile = $ret;
    local *Tk::tk_getOpenFile = $ret;
    local *Tk::FBox::Show = $ret if defined &Tk::FBox::Show;
    local *Tk::FileSelect::Show = $ret if defined &Tk::FileSelect::Show;
    local *Tk::FileDialog::Show = $ret if defined &Tk::FileDialog::Show;
    if (eval { $b->invoke; 1 }) {
        _mark($f);
        _log("Load done");
        if ($AUTORUN) { $mw->after(800, sub { eval { _press_run($mw, 'auto run') } }); }
    }
    else {
        my $err = $@;
        if ($tries < 4) {
            _log("Load failed (retry): $err");
            $mw->after(700, sub { eval { _autoload($mw, 150, -1, $tries + 1) } });
        }
        else { _log("Load failed: $err"); }
    }
}
eval {
    require Tk;
    require Tk::MainWindow;
    no strict 'refs';
    no warnings;
    my $orig = \&Tk::MainWindow::new;
    *Tk::MainWindow::new = sub {
        my $mw = $orig->(@_);
        if (!$done++) {
            _log("main window created" . ($BATCH ? " (batch $BATCH)" : ""));
            if ($LOAD) { eval { $mw->after($DELAY, sub { eval { _autoload($mw, 0) } }) } or _log("schedule failed: $@"); }
            if ($BATCH) {
                $trig_seen = _read_trig();
                eval { $mw->repeat($TRIG, sub { eval { _check_trigger($mw) } }) };
            }
        }
        return $mw;
    };
    1;
} or _log("hook failed: $@");
1;
"""

def _perl_hook_dir():
    return os.path.join(os.path.expanduser("~"), ".dvgui_tool", "perl")

_perl_tokens = {}
_perl_token_n = [0]

def _perl_new_token(work_dir):
    _perl_token_n[0] += 1
    tok = "%d_%d_%d" % (os.getpid(), int(time.time() * 1000) % 100000000, _perl_token_n[0])
    _perl_tokens[os.path.realpath(work_dir)] = tok
    return tok

def _perl_marker(work_dir):
    tok = _perl_tokens.get(os.path.realpath(work_dir))
    if tok:
        return os.path.join(_perl_hook_dir(), "done_tok_" + tok)
    return os.path.join(_perl_hook_dir(), "done_" + os.path.realpath(work_dir).replace("/", "%"))

def _perl_in_gui(work_dir, since):
    """True when the Perl module runs inside the process that owns the dvgui window."""
    return any("main window created" in l for l in _perl_log_lines(work_dir, since))

def _perl_hook_ok(set_to=None):
    """Remember whether the Perl hook works here; then dvgui windows open in parallel."""
    f = os.path.join(_perl_hook_dir(), "hook_ok2")
    try:
        if set_to is True and not os.path.exists(f):
            open(f, "w").close()
        elif set_to is False and os.path.exists(f):
            os.remove(f)
    except Exception:
        pass
    return os.path.exists(f)

def _perl_fast_watch(work_dir, cfg, t0):
    if os.path.exists(_perl_marker(work_dir)):
        log("> Auto Load CFG (%s): loaded %s  (inside dvgui)" % (os.path.basename(work_dir), cfg))
        return
    if time.time() - t0 < 25:
        return w.after(300, lambda: _perl_fast_watch(work_dir, cfg, t0))
    _perl_log_report(work_dir, t0)
    _perl_hook_ok(False)
    log("> Auto Load CFG (%s): not loaded - please press Load in that dvgui (next RUN uses the slower safe mode)"
        % os.path.basename(work_dir))

def _perl_log_report(work_dir, since):
    """Show what the Perl module inside dvgui did (or that it never loaded)."""
    mine = _perl_log_lines(work_dir, since)
    if not mine:
        log("> Auto Load CFG: Perl hook was not loaded by dvgui (wrapper may clear PERL5OPT) - trying X click")
    elif not any("main window created" in l for l in mine):
        log("> Auto Load CFG: Perl hook loaded, but not in the dvgui window process - trying X click")
    else:
        for l in mine[-4:]:
            log(">   perl hook: " + l.split(" : ", 1)[-1])

def _perl_log_lines(work_dir, since):
    f = os.path.join(_perl_hook_dir(), "autoload.log")
    tok = _perl_tokens.get(os.path.realpath(work_dir))
    key = (" tok=" + tok + " ") if tok else ("cwd=" + os.path.realpath(work_dir) + " ")
    lines = []
    try:
        # no mtime check: on NFS the file server clock may differ from this host
        if os.path.isfile(f):
            fh = open(f, "rb")
            try:
                lines = [safe_unicode(l.decode("utf-8", "replace")).rstrip() for l in fh.readlines()[-200:]]
            finally:
                fh.close()
    except Exception:
        lines = []
    out = []
    for l in lines:
        if key not in l:
            continue
        try:
            t = time.mktime(time.strptime(l.split(" pid=", 1)[0].strip(), "%a %b %d %H:%M:%S %Y"))
        except Exception:
            t = since
        if t >= int(since) - 1:
            out.append(l)
    return out

_dvgui_batch = {"id": "", "dirs": [], "xwins": {}, "n": 0}
_launch_batch = [""]

def begin_dvgui_batch():
    """Start a new 'one-click' batch: the play button later presses Run only in these dvgui windows."""
    _dvgui_batch["n"] += 1
    bid = "%d_%d_%d" % (os.getpid(), int(time.time()), _dvgui_batch["n"])
    _dvgui_batch.update({"id": bid, "dirs": [], "xwins": {}})
    _launch_batch[0] = bid
    try:
        # create the (empty) trigger now: dvgui then only sees its content change (no NFS lookup delay)
        d = _perl_hook_dir()
        if not os.path.isdir(d):
            os.makedirs(d)
        open(os.path.join(d, "run_" + bid), "w").close()
    except Exception:
        pass
    return bid

def end_dvgui_batch():
    _launch_batch[0] = ""
    run_on_main(update_play_button)

def dvgui_perl_env(work_dir, batch=""):
    """Environment for launching dvgui with the Perl module (auto Load / Run), or None."""
    want_load = ui_val("auto_load_cfg_var") not in ("", "0") and bool(_dvgui_pick_cfg(work_dir))
    if not want_load and not batch:
        return None
    d = _perl_hook_dir()
    try:
        if not os.path.isdir(d):
            os.makedirs(d)
        code = _DVGUI_PERL_MODULE % {"dir": d.replace("'", "")}
        mod = os.path.join(d, "dvgui_autoload.pm")
        old = ""
        if os.path.isfile(mod):
            fh = open(mod, "rb")
            try:
                old = fh.read().decode("utf-8", "replace")
            finally:
                fh.close()
        if old != code:
            fh = open(mod, "wb")
            try:
                fh.write(code.encode("utf-8"))
            finally:
                fh.close()
        mk = _perl_marker(work_dir)
        if os.path.exists(mk):
            os.remove(mk)
    except Exception as e:
        log("> Auto Load CFG: cannot prepare Perl hook: " + safe_unicode(e))
        return None
    if " " in d:
        return None
    env = dict(os.environ)
    env["PERL5OPT"] = (env.get("PERL5OPT", "") + " -I" + d + " -Mdvgui_autoload").strip()
    env["DVGUI_TOOL_LOAD"] = "1" if want_load else "0"
    env["DVGUI_TOOL_AUTORUN"] = "1" if (want_load and ui_val("auto_run_var") not in ("", "0")) else "0"
    env["DVGUI_TOOL_BATCH"] = batch or ""
    env["DVGUI_TOOL_TOKEN"] = _perl_new_token(work_dir)
    env["DVGUI_TOOL_CFG"] = _dvgui_pick_cfg(work_dir) if want_load else ""
    env["DVGUI_TOOL_LOAD_DELAY"] = str(_setting_int("load_delay_ms", 0, 5000))
    env["DVGUI_TOOL_TRIG_MS"] = str(_setting_int("trigger_ms", 200, 10000))
    return _native_env(env)

def _native(x):
    """Plain byte str on Python 2 (Popen env / argv), text on Python 3."""
    if str is bytes and isinstance(x, type(u"")):
        return x.encode("utf-8")
    return x

def _native_env(env):
    return dict([(_native(k), _native(v)) for k, v in env.items()])

_tk_send_ok = [None]

def tk_send_allowed():
    """False when the X server is 'insecure' (xhost +): Tk send is refused then."""
    if _tk_send_ok[0] is None:
        try:
            me = w.tk.call("tk", "appname")
            w.tk.call("send", me, "set __dvt_probe 1")
            _tk_send_ok[0] = True
        except Exception as e:
            _tk_send_ok[0] = "insecure" not in safe_unicode(e).lower()
    return _tk_send_ok[0]

_xq = {"queue": [], "busy": False}
_DVGUI_TITLE_RE = re.compile(r"physical design verification|dvgui", re.I)

def _xq_launch_next():
    if _xq["busy"] or not _xq["queue"]:
        return
    if _perl_hook_ok() and setting("open_mode") != "seq":
        # the hook just proved itself: start the rest in parallel
        rest, _xq["queue"] = _xq["queue"], []
        for d, b in rest:
            launch_dvgui_process(d, b)
        return
    work_dir, batch = _xq["queue"].pop(0)
    xa = None if os.environ.get("DVGUI_AUTOLOAD_X") == "0" else get_xauto()
    if xa is None:
        log("> Auto Load CFG: X library not usable from Python (libX11) - using Perl hook / Tk send only")
    devnull = open(os.devnull, 'wb')
    popen_kwargs = dict(cwd=work_dir, stdin=devnull, stdout=devnull, stderr=devnull, close_fds=True)
    if hasattr(os, 'setsid'):
        popen_kwargs['preexec_fn'] = os.setsid
    perl_env = dvgui_perl_env(work_dir, batch)
    if perl_env:
        popen_kwargs['env'] = perl_env
    if xa is None:
        try:
            _dvgui_watch_begin()
            sp.Popen(dvgui_cmd(), **popen_kwargs)
            log("> dvgui in " + work_dir + ("  (auto Load " + os.path.basename(_dvgui_pick_cfg(work_dir)) + " if dvgui is Perl/Tk)" if perl_env else ""))
        except Exception as e:
            log("> Launch dvgui error: " + safe_unicode(e))
        devnull.close()
        return w.after(10, _xq_launch_next)
    st = {"dir": work_dir, "cfg": _dvgui_pick_cfg(work_dir), "t0": time.time(), "step": "window",
          "before": set(xa.titled_windows().keys()), "win": None, "btn": None, "tries": 0, "t3": 0, "batch": batch}
    _xq["busy"] = True
    try:
        sp.Popen(dvgui_cmd(), **popen_kwargs)
        devnull.close()
        log("> dvgui in " + work_dir + "  (auto Load " + os.path.basename(st["cfg"]) + ")")
    except Exception as e:
        devnull.close()
        log("> Launch dvgui error: " + safe_unicode(e))
        _xq["busy"] = False
        w.after(10, _xq_launch_next)
        return
    w.after(500, lambda: _xq_step(st))

def _xq_done(st, msg):
    if msg:
        log("> Auto Load CFG (%s): %s" % (os.path.basename(st["dir"]), msg))
    _xq["busy"] = False
    w.after(200, _xq_launch_next)

def _xq_step(st):
    xa = get_xauto()
    try:
        now = time.time()
        if st["step"] in ("window", "perlwait") and os.path.exists(_perl_marker(st["dir"])):
            # the Perl module inside dvgui pressed Load: no X work needed
            _perl_hook_ok(True)
            if (setting("open_mode") == "seq" and ui_val("auto_run_var") not in ("", "0")
                    and not any("Run" in l for l in _perl_log_lines(st["dir"], st["t0"]))):
                st.setdefault("t_run", now)
                if now - st["t_run"] < 8:
                    return w.after(150, lambda: _xq_step(st))  # one-by-one: wait for Run too
            return _xq_done(st, "loaded " + st["cfg"] + "  (inside dvgui)")
        if (st["step"] in ("window", "perlwait") and _xq["queue"] and setting("open_mode") != "seq"
                and _perl_in_gui(st["dir"], st["t0"])):
            # Perl started inside this dvgui -> the hook works: open all the others now
            _perl_hook_ok(True)
            rest, _xq["queue"] = _xq["queue"], []
            log("> Auto Load CFG: Perl hook works - opening the other %d dvgui at once" % len(rest))
            for d, b in rest:
                launch_dvgui_process(d, b)
        if st["step"] == "window":
            for win, title in xa.titled_windows().items():
                if win not in st["before"] and _DVGUI_TITLE_RE.search(title):
                    st["win"], st["step"], st["t3"] = win, "perlwait", now
                    break
            else:
                if now - st["t0"] > 30:
                    return _xq_done(st, "dvgui window did not appear - press Load yourself")
            return w.after(300, lambda: _xq_step(st))
        if st["step"] == "perlwait":
            if "hook_loaded" not in st:
                # only 'main window created' proves the module is in the dvgui window's process
                st["hook_loaded"] = _perl_in_gui(st["dir"], st["t0"])
            if not st["hook_loaded"] and now - st["t3"] < 1.0:
                st.pop("hook_loaded")  # the log line may still be on its way
                return w.after(150, lambda: _xq_step(st))
            if st["hook_loaded"]:
                gave_up = any(("Load failed:" in l or "Load button not found" in l or "no dvgui_run.cfg" in l)
                              for l in _perl_log_lines(st["dir"], st["t0"]))
                if not gave_up and now - st["t3"] < 60:
                    return w.after(150, lambda: _xq_step(st))
                _perl_log_report(st["dir"], st["t0"])
                if not gave_up or not setting("x_fallback"):
                    return _xq_done(st, "Perl hook did not finish Load in 60 s - press Load yourself")
                log("> Auto Load CFG: Perl hook could not Load - trying X click")
                st["step"], st["t1"] = "button", now
                return w.after(10, lambda: _xq_step(st))
            _perl_log_report(st["dir"], st["t0"])
            if not setting("x_fallback"):
                return _xq_done(st, "Perl hook not available and X click is off in Settings - press Load yourself")
            st["step"], st["t1"] = "button", now
            return w.after(10, lambda: _xq_step(st))
        if st["step"] == "button":
            found = xa.find_button_row(st["win"])
            if not found:
                if now - st["t1"] > 15:
                    return _xq_done(st, "Load button not found - press Load yourself")
                return w.after(400, lambda: _xq_step(st))
            st["btn"] = found
            st["step"] = "click"
            return w.after(10, lambda: _xq_step(st))
        if st["step"] == "click":
            st["before_dlg"] = set(xa.titled_windows().keys())
            btn, a = st["btn"]
            xa.click(btn, a.width, a.height, use_xtest=st["tries"] > 0)
            st["tries"] += 1
            st["step"], st["t2"] = "dialog", now
            return w.after(300, lambda: _xq_step(st))
        if st["step"] == "dialog":
            for win, title in xa.titled_windows().items():
                if win not in st["before_dlg"]:
                    st["dlg"], st["step"] = win, "type"
                    xa.focus(win)
                    return w.after(400, lambda: _xq_step(st))
            if now - st["t2"] > 3:
                if st["tries"] < 2 and xa.xt:
                    st["step"] = "click"
                    return w.after(100, lambda: _xq_step(st))
                return _xq_done(st, "no file dialog after pressing Load - press Load yourself")
            return w.after(250, lambda: _xq_step(st))
        if st["step"] == "type":
            xa.type_text(st["dlg"], st["cfg"] + "\n")
            if st.get("batch") and st["batch"] == _dvgui_batch["id"]:
                _dvgui_batch["xwins"][st["dir"]] = st["win"]
            if ui_val("auto_run_var") not in ("", "0"):
                win = st["win"]
                w.after(1500, lambda: _x_press_run(win, st["dir"], "auto run"))
                if setting("open_mode") == "seq":
                    msg = "loaded " + st["cfg"]
                    return w.after(2200, lambda: _xq_done(st, msg))
            return _xq_done(st, "loaded " + st["cfg"])
    except Exception as e:
        return _xq_done(st, "error " + safe_unicode(e))

def _x_press_run(win, work_dir, why):
    xa = get_xauto()
    if xa is None:
        return False
    try:
        found = xa.find_button_row(win, index=2)
        if not found:
            log("> Run (%s): Run button not found" % os.path.basename(work_dir))
            return False
        xa.click(found[0], found[1].width, found[1].height)
        log("> Run pressed in dvgui (%s, %s)" % (os.path.basename(work_dir), why))
        return True
    except Exception as e:
        log("> Run (%s) error: %s" % (os.path.basename(work_dir), safe_unicode(e)))
        return False

def detect_dvgui_real_cmd():
    """Command line of a running dvgui behind the site wrapper (from /proc), or ''."""
    best = ""
    try:
        for pid in os.listdir("/proc"):
            if not pid.isdigit() or int(pid) == os.getpid():
                continue
            try:
                fh = open("/proc/%s/cmdline" % pid, "rb")
                try:
                    parts = [x.decode("utf-8", "replace") for x in fh.read().split(b"\0") if x]
                finally:
                    fh.close()
            except Exception:
                continue
            if len(parts) >= 2 and re.search(r"perl|wish|tclsh", os.path.basename(parts[0])) \
                    and any(re.search(r"dvgui", os.path.basename(x), re.I) and "dvgui_tool" not in os.path.basename(x)
                            for x in parts[1:]):
                best = " ".join([("'%s'" % x) if " " in x else x for x in parts])
                break
    except Exception:
        pass
    return best

def show_text_window(title, text):
    top = tk.Toplevel(w)
    top.title(title)
    top.geometry("900x420")
    t = tk.Text(top, wrap='none', font=("Courier", 9))
    t.pack(fill='both', expand=True)
    t.insert('end', text)
    t.see('end')
    tk.Button(top, text="Close", command=top.destroy).pack(pady=4)

def open_settings_dialog():
    top = tk.Toplevel(w)
    top.title("Settings")
    top.transient(w)
    top.resizable(False, False)
    body = tk.Frame(top, padx=14, pady=10)
    body.pack(fill='both', expand=True)
    v_mode = tk.StringVar(value=setting("open_mode"))
    v_newer = tk.IntVar(value=1 if setting("prefer_newer_cfg") else 0)
    v_delay = tk.StringVar(value=str(_setting_int("load_delay_ms", 0, 5000)))
    v_trig = tk.StringVar(value=str(_setting_int("trigger_ms", 200, 10000)))
    v_cmd = tk.StringVar(value=setting("dvgui_cmd") or "dvgui")
    v_x = tk.IntVar(value=1 if setting("x_fallback") else 0)
    def section(row, icon, text):
        tk.Label(body, text=" " + text, image=get_icon(icon, "#2C3E50") or "", compound='left',
                 font=("Helvetica", 10, "bold"), anchor='w').grid(row=row, column=0, columnspan=3, sticky='w', pady=(10, 2))
    r = 0
    section(r, "play", "After dvgui opens"); r += 1
    tk.Checkbutton(body, text="Auto Load: press Load with the cfg", variable=auto_load_cfg_var).grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    tk.Checkbutton(body, text="Auto Run: press Run after Load", variable=auto_run_var).grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    section(r, "list", "How RUN ALL opens dvgui"); r += 1
    tk.Radiobutton(body, text="All at once (fastest)", variable=v_mode, value="parallel").grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    tk.Radiobutton(body, text="One by one: open -> Load -> (Run) -> next", variable=v_mode, value="seq").grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    section(r, "file", "Which cfg to load"); r += 1
    tk.Radiobutton(body, text="dvgui_run.cfg first, else dvgui.cfg", variable=v_newer, value=0).grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    tk.Radiobutton(body, text="Use dvgui.cfg when it is newer than dvgui_run.cfg (just regenerated by mkdir & RUN)", variable=v_newer, value=1).grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    section(r, "clock", "Speed"); r += 1
    tk.Label(body, text="Wait before pressing Load (ms):").grid(row=r, column=0, sticky='w', padx=16)
    tk.Spinbox(body, from_=0, to=5000, increment=100, width=6, textvariable=v_delay).grid(row=r, column=1, sticky='w')
    tk.Label(body, text="(default 400; raise it if dvgui overwrites the loaded fields)", fg="#7F8C8D").grid(row=r, column=2, sticky='w'); r += 1
    tk.Label(body, text="Play button check interval (ms):").grid(row=r, column=0, sticky='w', padx=16)
    tk.Spinbox(body, from_=200, to=10000, increment=100, width=6, textvariable=v_trig).grid(row=r, column=1, sticky='w')
    tk.Label(body, text="(default 1000; smaller = faster)", fg="#7F8C8D").grid(row=r, column=2, sticky='w'); r += 1
    section(r, "terminal", "Command that starts dvgui"); r += 1
    e_cmd = tk.Entry(body, textvariable=v_cmd, width=70)
    e_cmd.grid(row=r, column=0, columnspan=2, sticky='we', padx=16)
    def do_detect():
        c = detect_dvgui_real_cmd()
        if c:
            v_cmd.set(c)
        else:
            mb.showinfo("Detect", "No running dvgui found.\nOpen one dvgui by hand (keep it open), then press Detect again.", parent=top)
    b_det = tk.Button(body, text=" Detect", command=do_detect, image=get_icon("search", "#000000") or "", compound='left')
    b_det._icon_done = True
    b_det.grid(row=r, column=2, sticky='w'); r += 1
    tk.Label(body, text="Default: dvgui (through the site wrapper). Detect reads the real command behind the wrapper; running it directly skips the wrapper start-up time.",
             fg="#7F8C8D", wraplength=620, justify='left').grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    section(r, "gear", "Other"); r += 1
    tk.Checkbutton(body, text="If the in-dvgui hook is not available, click Load by simulated mouse/keyboard (one by one)", variable=v_x).grid(row=r, column=0, columnspan=3, sticky='w', padx=16); r += 1
    f_tools = tk.Frame(body)
    f_tools.grid(row=r, column=0, columnspan=3, sticky='w', padx=16, pady=(4, 0)); r += 1
    def do_log():
        f = os.path.join(_perl_hook_dir(), "autoload.log")
        txt = ""
        try:
            fh = open(f, "rb")
            try:
                txt = fh.read().decode("utf-8", "replace")
            finally:
                fh.close()
        except Exception:
            txt = "(no log yet: " + f + ")"
        show_text_window("Auto Load log", "\n".join(txt.splitlines()[-300:]))
    def do_reset():
        _perl_hook_ok(False)
        mb.showinfo("Reset", "Reset done: the next RUN checks again whether the in-dvgui hook works.", parent=top)
    for text, icon, cmd_ in ((" Log", "text", do_log), (" Reset detection", "refresh", do_reset)):
        b = tk.Button(f_tools, text=text, image=get_icon(icon, "#000000") or "", compound='left', command=cmd_)
        b._icon_done = True
        b.pack(side='left', padx=(0, 6))
    bar = tk.Frame(top, padx=12, pady=10)
    bar.pack(fill='x')
    def do_save():
        TOOL_SETTINGS["open_mode"] = v_mode.get()
        TOOL_SETTINGS["prefer_newer_cfg"] = bool(v_newer.get())
        for key, var, lo, hi in (("load_delay_ms", v_delay, 0, 5000), ("trigger_ms", v_trig, 200, 10000)):
            try:
                TOOL_SETTINGS[key] = max(lo, min(hi, int(var.get())))
            except Exception:
                pass
        TOOL_SETTINGS["dvgui_cmd"] = v_cmd.get().strip() or "dvgui"
        TOOL_SETTINGS["x_fallback"] = bool(v_x.get())
        TOOL_SETTINGS["auto_load"] = auto_load_cfg_var.get()
        TOOL_SETTINGS["auto_run"] = auto_run_var.get()
        _dvgui_kind_cache.clear()
        if save_tool_settings():
            log("> Settings saved: " + _settings_file())
        top.destroy()
    def do_default():
        v_mode.set(TOOL_SETTINGS_DEFAULT["open_mode"])
        v_newer.set(0)
        v_delay.set(str(TOOL_SETTINGS_DEFAULT["load_delay_ms"]))
        v_trig.set(str(TOOL_SETTINGS_DEFAULT["trigger_ms"]))
        v_cmd.set(TOOL_SETTINGS_DEFAULT["dvgui_cmd"])
        v_x.set(1)
    for text, icon, bg, cmd_ in ((" Cancel", "cross", "#7F8C8D", top.destroy), (" Save", "save", "#27AE60", do_save)):
        b = tk.Button(bar, text=text, image=get_icon(icon, "#FFFFFF") or "", compound='left', bg=bg, fg="#FFFFFF",
                      font=("Helvetica", 9, "bold"), padx=10, command=cmd_)
        b._icon_done = True
        b.pack(side='right', padx=4)
    b = tk.Button(bar, text=" Default", image=get_icon("eraser", "#000000") or "", compound='left', command=do_default)
    b._icon_done = True
    b.pack(side='left', padx=4)
    top.bind("<Escape>", lambda e: top.destroy())
    try:
        top.update_idletasks()
        top.geometry("+%d+%d" % (w.winfo_rootx() + 80, w.winfo_rooty() + 60))
    except Exception:
        pass

def run_last_batch():
    """Play button: press Run only in the dvgui windows of the last one-click launch."""
    b = _dvgui_batch
    if not b["id"] or not b["dirs"]:
        mb.showinfo("Run", "No one-click dvgui launch yet.\nUse 'mkdir & RUN dvgui ALL' or 'RUN dvgui ALL' first.")
        return
    t0 = time.time()
    try:
        d = _perl_hook_dir()
        if not os.path.isdir(d):
            os.makedirs(d)
        fh = open(os.path.join(d, "run_" + b["id"]), "w")
        fh.write("%f\n" % t0)
        fh.close()
    except Exception as e:
        log("> Run trigger error: " + safe_unicode(e))
    for wd, win in list(b["xwins"].items()):
        _x_press_run(win, wd, "play button")
    names = ", ".join([os.path.basename(x) for x in b["dirs"]])
    log("> Play: pressing Run in the last launched dvgui windows: " + names)
    def report():
        ok = []
        for wd in b["dirs"]:
            if wd in b["xwins"] or any("Run pressed" in l for l in _perl_log_lines(wd, t0)):
                ok.append(os.path.basename(wd))
        missing = [os.path.basename(x) for x in b["dirs"] if os.path.basename(x) not in ok]
        log("> Play: Run pressed in %d/%d dvgui%s" % (len(ok), len(b["dirs"]),
            ("  (no answer: " + ", ".join(missing) + " - closed, or press Run there yourself)") if missing else ""))
    w.after(2500, report)

def update_play_button():
    try:
        btn_play_last
    except NameError:
        return
    if _dvgui_batch["id"] and _dvgui_batch["dirs"]:
        btn_play_last.config(state="normal", bg="#27AE60")
    else:
        btn_play_last.config(state="disabled", bg="#D5D8DC")
    recolor_button_icon(btn_play_last)

def launch_dvgui_process(work_dir, batch=None):
    cfg = os.path.join(work_dir, "dvgui_run.cfg")
    try:
        prev = os.path.getmtime(cfg) if os.path.isfile(cfg) else 0
        _dvgui_launch_epochs[os.path.abspath(work_dir)] = (prev, time.time())
    except Exception:
        pass
    devnull = None
    try:
        devnull = open(os.devnull, 'wb')
        kwargs = dict(cwd=work_dir, stdin=devnull, stdout=devnull, stderr=devnull, close_fds=True)
        if hasattr(os, 'setsid'):
            kwargs['preexec_fn'] = os.setsid
        if batch is None:
            batch = _launch_batch[0]
        if batch and batch == _dvgui_batch["id"] and work_dir not in _dvgui_batch["dirs"]:
            _dvgui_batch["dirs"].append(work_dir)
        cmd = _dvgui_wrapper_cmd(work_dir)
        auto_on = ui_val("auto_load_cfg_var") not in ("", "0")
        seq = setting("open_mode") == "seq"
        perl_env = dvgui_perl_env(work_dir, batch) if (not cmd and auto_on and not seq and _perl_hook_ok()) else None
        if perl_env:
            # fast mode: the Perl hook worked before -> open all dvgui windows at once
            kwargs['env'] = perl_env
            sp.Popen(dvgui_cmd(), **kwargs)
            cfg_now = _dvgui_pick_cfg(work_dir)
            log("> dvgui in " + work_dir + "  (auto Load " + os.path.basename(cfg_now) + ")")
            t0 = time.time()
            run_on_main(lambda: w.after(300, lambda: _perl_fast_watch(work_dir, cfg_now, t0)))
        elif not cmd and _dvgui_pick_cfg(work_dir) and auto_on:
            # safe mode: one window at a time (Perl hook, then X click as fallback)
            _xq["queue"].append((work_dir, batch))
            run_on_main(_xq_launch_next)
        elif cmd:
            sp.Popen(cmd, **kwargs)
            log("> dvgui in " + work_dir + "  (auto Load " + os.path.basename(_dvgui_pick_cfg(work_dir)) + ")")
        else:
            benv = dvgui_perl_env(work_dir, batch) if (batch and not cmd) else None
            if benv:
                kwargs['env'] = benv
            sp.Popen(dvgui_cmd(), **kwargs)
            why = "Auto Load is off" if ui_val("auto_load_cfg_var") in ("", "0") else "no dvgui_run.cfg / dvgui.cfg in this folder"
            log("> dvgui in " + work_dir + "  (no auto Load: " + why + ")")
    except Exception as e:
        log("> Launch dvgui error: " + safe_unicode(e))
        _dvgui_launch_epochs.pop(os.path.abspath(work_dir), None)
    finally:
        if devnull:
            try:
                devnull.close()
            except Exception:
                pass

def _prepare_folder(p, fn_lower):
    if fn_lower in ("drc", "aerc"):
        src = resolve_path(var_pwr_tcl_drc.get())
        dst = os.path.join(p, "power.tcl")
        if not os.path.exists(dst) and src and os.path.isfile(src):
            try:
                shutil.copyfile(src, dst)
                log("> Copied power.tcl to " + p)
            except Exception as e:
                log("> Copy power.tcl error: " + safe_unicode(e))
    if fn_lower == "focalcheck":
        src = resolve_path(var_pwr_tcl.get())
        dst = os.path.join(p, "power_trace.tcl")
        if not os.path.exists(dst) and src and os.path.isfile(src):
            try:
                shutil.copyfile(src, dst)
                log("> Copied power_trace.tcl to " + p)
            except Exception as e:
                log("> Copy power_trace.tcl error: " + safe_unicode(e))

def run_single_folder(fn_lower):
    if not check_rule_permissions():
        return
    d_str = de_var.get().strip()
    if not d_str:
        log("> Error: Dir cannot be empty!")
        return
    issues = validate_embed_params()
    if issues:
        msg = "The following EMBED parameters are incomplete or invalid:\n\n" + "\n".join(issues) + "\n\nDo you still want to proceed and generate files?"
        if not mb.askyesno("Warning: Invalid Parameters", msg):
            return
    p = os.path.join(d_str, fn_lower)
    if not os.path.exists(p):
        try:
            os.makedirs(p)
        except Exception as e:
            log("> Mkdir error (" + p + "): " + safe_unicode(e))
            return
    _prepare_folder(p, fn_lower)
    f = os.path.join(p, "dvgui.cfg")
    if not os.path.exists(f) or mb.askyesno("Overwrite Confirmation", "Folder [" + fn_lower + "] already contains dvgui.cfg. Overwrite?"):
        try:
            write_text_file(f, generate_single_cfg(fn_lower, p), 0o666)
        except Exception as e:
            log("> Write cfg error: " + safe_unicode(e))
    launch_dvgui_process(p)
    w.after(500, trigger_block_health_refresh)

def run_full():
    execute_core(1, 0, 1)

def run_dvgui_only():
    execute_core(0, 1, 1)

def run_original():
    execute_core(mk_var.get(), no_cfg_var.get(), run_var.get())

def execute_core(do_mk, skip_cfg, do_run):
    if not check_rule_permissions():
        return
    save_all_current_inputs_to_history()
    d_str = de_var.get().strip()
    f_str = fe.get().strip()
    if not d_str or not f_str:
        log("> Error: Dir or Folders cannot be empty!")
        return
    if not skip_cfg:
        issues = validate_embed_params()
        if issues:
            msg = "The following EMBED parameters are incomplete or invalid:\n\n" + "\n".join(issues) + "\n\nDo you still want to proceed and generate files?"
            if not mb.askyesno("Warning: Invalid Parameters", msg):
                return
    fs = [fn.lower().strip("/") for fn in f_str.split() if fn.lower().strip("/") not in ("gds", "")]
    existing_cfg_folders = [fn for fn in fs if os.path.exists(os.path.join(d_str, fn, "dvgui.cfg"))] if not skip_cfg else []
    overwrite_all = True
    if existing_cfg_folders:
        overwrite_all = mb.askyesno("Overwrite Confirmation", "The following folders already contain dvgui.cfg:\n" + ", ".join(existing_cfg_folders) + "\n\nOverwrite these configuration files?")
    if do_run:
        begin_dvgui_batch()
    for fn_lower in fs:
        p = os.path.join(d_str, fn_lower)
        ex = os.path.exists(p)
        if not ex and do_mk:
            try:
                os.makedirs(p)
                ex = True
            except Exception as e:
                log("> Mkdir batch error (" + p + "): " + safe_unicode(e))
        if not ex:
            log("> Skip " + fn_lower + ": Dir not found")
            continue
        _prepare_folder(p, fn_lower)
        f = os.path.join(p, "dvgui.cfg")
        if not skip_cfg and (not os.path.exists(f) or overwrite_all):
            try:
                write_text_file(f, generate_single_cfg(fn_lower, p), 0o666)
            except Exception as e:
                log("> Write batch cfg error: " + safe_unicode(e))
        if do_run:
            launch_dvgui_process(p)
    if do_run:
        end_dvgui_batch()
    w.after(500, trigger_block_health_refresh)

def cmd(ev):
    c = te.get().strip()
    if not c:
        return
    save_input_history_entry("cmd", c)
    te.delete(0, 'end')
    log("> " + c)
    try:
        sp.Popen(c, shell=True, cwd=(de_var.get().strip() if os.path.isdir(de_var.get().strip()) else None))
    except Exception as e:
        log("> Shell cmd error: " + safe_unicode(e))

def brw_dir(entry_var):
    curr = resolve_path(entry_var.get())
    init_dir = curr if os.path.isdir(curr) else (os.path.dirname(curr) if os.path.isfile(curr) else os.getcwd())
    sel = fd.askdirectory(initialdir=init_dir)
    if sel:
        entry_var.set(safe_unicode(sel))
        if entry_var is de_var:
            check_dir_status()

def set_def_folders():
    fe.delete(0, 'end')
    fe.insert(0, "aerc/ ant/ drc/ focalcheck/ jump/ lvs/ gds/")
    update_dynamic_folder_ui()

def set_def_cfg():
    with AutoFill():
        var_cold_pwr.set("?VDD? ?VCC?")
        var_pwr_name.set("?VDD? ?VCC?")
        var_gnd_name.set("?VGG? ?VSS? ?GND? VGL")
        for var in (var_layout_path, var_layout_pri, var_src_path, var_src_pri, var_pwr_tcl, var_pwr_tcl_drc):
            var.set("")
        var_v.set("DISABLE")
    _auto_values.clear()
    sync_vars_from_text()
    if smart_var.get() == 1:
        parse_dir_for_fp()
    check_embed_statuses()

def update_cfg_text_from_vars(force=False):
    m = mode_var.get()
    if m == "text":
        update_preview_cfg()
    elif m == "laker":
        update_laker_paths(proj_changed=False)

def get_f_opts():
    if lock_f_var.get() == 1:
        return ["NEXCHIP", "POWERCHIP", "HLMC", "UMC"]
    return get_subdirs(BASE_CMD_DIR)

def on_lock_toggle():
    if syncing_from_text:
        return
    update_option_menu(om_f, var_f, get_f_opts(), var_f.get())

def update_dynamic_folder_ui():
    for widget in frame_folder_comfiles.winfo_children():
        if widget != f_basic:
            widget.destroy()
    for widget in frame_single_run_btns.winfo_children():
        widget.destroy()
    fs = fe.get().strip().split()
    valid_folders = [f.lower().strip("/") for f in fs if f.lower().strip("/") not in ["focalcheck", "gds", ""]]
    all_run_folders = [f.lower().strip("/") for f in fs if f.lower().strip("/") not in ["gds", ""]]
    update_option_menu(om_preview, preview_folder_var, valid_folders + (["focalcheck"] if "focalcheck" in fe.get().lower() else []), preview_folder_var.get())
    c_files = get_dvgui_files(get_comfile_dir())
    m_val = var_m.get().lower()
    for fn in valid_folders:
        if fn not in folder_comfile_vars:
            var = tk.StringVar()
            var.trace('w', lambda *args: update_cfg_text_from_vars())
            folder_comfile_vars[fn] = var
        row_f = tk.Frame(frame_folder_comfiles)
        row_f.pack(fill='x', anchor='w', pady=1)
        tk.Label(row_f, text=fn + " comFile:", width=12, anchor='w').pack(side='left')
        matched_def = None
        cur = folder_comfile_vars[fn].get()
        if skip_overwrite_var.get() == 1 and cur in c_files:
            matched_def = cur
        else:
            fn_pat = re.compile(r'(^|[^a-z])' + re.escape(fn) + r'([^a-z]|$)')
            for want_m in ([m_val] if m_val else []) + [""]:
                for fitem in c_files:
                    fl = fitem.lower()
                    if fn_pat.search(fl) and (not want_m or want_m in fl):
                        matched_def = fitem
                        break
                if matched_def:
                    break
            if not matched_def:
                for fitem in c_files:
                    if fn in fitem.lower():
                        matched_def = fitem
                        break
        om = tk.OptionMenu(row_f, folder_comfile_vars[fn], "")
        om.pack(side='left', fill='x', expand=True)
        update_option_menu(om, folder_comfile_vars[fn], c_files, matched_def or cur)
        lbl_cf_state = tk.Label(row_f, text="", width=6)
        lbl_cf_state.pack(side='right')
        status_label(lbl_cf_state, "ok" if folder_comfile_vars[fn].get() else "err", "" if folder_comfile_vars[fn].get() else "none")
    for fn in all_run_folders:
        btn1 = tk.Button(frame_single_run_btns, text="RUN " + fn, command=lambda f=fn: run_single_folder(f), bg="#5C7A95", fg="#FFFFFF", activebackground="#5C7A95", activeforeground="#FFFFFF")
        btn1.pack(side='left', fill='x', expand=True, padx=2)


def sync_vars_from_text():
    global syncing_from_text
    syncing_from_text = True
    try:
        f_opts = get_f_opts()
        update_option_menu(om_f, var_f, f_opts, var_f.get() or f_opts[0])
        update_option_menu(om_p, var_p, get_subdirs(get_p_path()), var_p.get())
        update_option_menu(om_t, var_t, get_subdirs(get_t_path()), var_t.get())
        update_option_menu(om_c, var_c, get_subdirs(get_c_path()), var_c.get())
        update_option_menu(om_m, var_m, get_m_opts(), var_m.get())
        fc_opts = get_subdirs(get_fc_path())
        update_option_menu(om_fc, var_fc, fc_opts, s_fc(fc_opts, var_fc.get()))
        update_option_menu(om_fc_cf, var_fc_comfile, get_dvgui_files(os.path.join(BASE_FC_DIR, var_f.get(), var_fc.get())), var_fc_comfile.get())
        update_dynamic_folder_ui()
    finally:
        syncing_from_text = False
    update_cfg_text_from_vars()

def on_f_change(*args):
    if syncing_from_text:
        return
    update_option_menu(om_p, var_p, get_subdirs(get_p_path()), var_p.get())
    fc_opts = get_subdirs(get_fc_path())
    update_option_menu(om_fc, var_fc, fc_opts, s_fc(fc_opts, var_fc.get()))
    update_dynamic_folder_ui()
    update_cfg_text_from_vars()

def on_p_change(*args):
    if syncing_from_text:
        return
    t_opts = get_subdirs(get_t_path())
    update_option_menu(om_t, var_t, t_opts, s_t(t_opts, var_t.get()))
    update_dynamic_folder_ui()
    update_cfg_text_from_vars()

def on_t_change(*args):
    if syncing_from_text:
        return
    update_option_menu(om_c, var_c, get_subdirs(get_c_path()), var_c.get())
    update_dynamic_folder_ui()
    update_cfg_text_from_vars()

def on_c_change(*args):
    if syncing_from_text:
        return
    update_option_menu(om_m, var_m, get_m_opts(), var_m.get())
    fc_opts = get_subdirs(get_fc_path())
    update_option_menu(om_fc, var_fc, fc_opts, s_fc(fc_opts, var_fc.get()))
    update_dynamic_folder_ui()
    update_cfg_text_from_vars()

def on_m_change(*args):
    if syncing_from_text:
        return
    update_dynamic_folder_ui()
    update_cfg_text_from_vars()

def on_v_change(*args):
    if syncing_from_text:
        return
    update_cfg_text_from_vars()

def on_fc_change(*args):
    if syncing_from_text:
        return
    update_option_menu(om_fc_cf, var_fc_comfile, get_dvgui_files(os.path.join(BASE_FC_DIR, var_f.get(), var_fc.get())), var_fc_comfile.get())
    update_cfg_text_from_vars()

def is_owner_current_user(path):
    try:
        st = os.lstat(path) if hasattr(os, 'lstat') else os.stat(path)
        if hasattr(os, 'getuid') and st.st_uid == os.getuid():
            return True
        if pwd and pwd.getpwuid(st.st_uid).pw_name == get_current_username():
            return True
    except Exception:
        pass
    return False

def _cleanable_dirs():
    d_str = de_var.get().strip()
    if not d_str or not os.path.isdir(d_str):
        return []
    out = []
    for f in fe.get().split():
        fn = f.lower().strip("/")
        if fn and fn != "gds":
            p = os.path.join(d_str, fn)
            if os.path.isdir(p):
                out.append(p)
    return out

def check_clean_dirs_requirements():
    dirs = _cleanable_dirs()
    return bool(dirs) and all([is_owner_current_user(p) for p in dirs])

def recursive_delete(path):
    if not os.path.exists(path) and not os.path.islink(path):
        return True
    if os.path.islink(path):
        try:
            os.unlink(path)
            return True
        except Exception as e:
            log("> Delete symlink error: " + safe_unicode(e))
            return False
    if os.path.isfile(path):
        try:
            try:
                os.remove(path)
            except OSError:
                os.chmod(path, 0o666)
                os.remove(path)
            return True
        except Exception as e:
            log("> Delete file error: " + safe_unicode(e))
            return False
    errors = []
    def onerror(func, p, exc_info):
        try:
            os.chmod(p, 0o777)
            func(p)
        except Exception as e:
            errors.append(safe_unicode(e))
    try:
        shutil.rmtree(path, onerror=onerror)
    except Exception as e:
        errors.append(safe_unicode(e))
    for e in errors[:5]:
        log("> Delete error: " + e)
    return not errors and not os.path.exists(path)

def ask_delete_level(block_dir, subdirs, run_files):
    """Dialog: choose what to delete. Returns (level, keep_run) or (None, None).
    level: 'verify' = verification sub-folders, 'block' = whole block folder."""
    top = tk.Toplevel(w)
    top.title("Delete")
    top.transient(w)
    top.resizable(False, False)
    res = [None, None]
    level_var = tk.StringVar(value="verify")
    keep_var = tk.IntVar(value=1 if run_files else 0)
    body = tk.Frame(top, padx=16, pady=12)
    body.pack(fill='both', expand=True)
    tk.Label(body, bitmap="warning", fg="#D35400").grid(row=0, column=0, rowspan=6, sticky='n', padx=(0, 14))
    tk.Label(body, text="Block: " + block_dir, font=("Helvetica", 10, "bold"), anchor='w').grid(row=0, column=1, sticky='w')
    tk.Label(body, text="What to delete:", anchor='w').grid(row=1, column=1, sticky='w', pady=(8, 2))
    names = ", ".join([os.path.basename(x) for x in subdirs]) or "-"
    opts = (("verify", "trash", "Verification folders only (gds kept)\n  " + names),
            ("block", "warn", "The WHOLE block folder (the %s folder itself and gds - cannot be undone)\n  " % os.path.basename(block_dir) + block_dir))
    cb = tk.Checkbutton(body, text=" " + "Keep dvgui_run.cfg and other *_run files (%d)" % len(run_files), variable=keep_var,
                        image=get_icon("save", "#2980B9") or "", compound='left')
    def on_level():
        if level_var.get() == "block" or not run_files:
            keep_var.set(0)
            cb.config(state='disabled')
        else:
            cb.config(state='normal')
    for i, (val, icon, text) in enumerate(opts):
        tk.Radiobutton(body, text=" " + text, variable=level_var, value=val, justify='left', anchor='w',
                       image=get_icon(icon, "#C0392B" if val == "block" else "#2C3E50") or "", compound='left',
                       indicatoron=1, command=on_level).grid(row=2 + i, column=1, sticky='w', pady=2)
    cb.grid(row=4, column=1, sticky='w', pady=(8, 2))
    on_level()
    bar = tk.Frame(top, padx=12, pady=10)
    bar.pack(fill='x')
    def do_ok():
        res[0] = level_var.get()
        res[1] = bool(keep_var.get())
        top.destroy()
    b_cancel = tk.Button(bar, text=" Cancel", image=get_icon("cross", "#FFFFFF") or "", compound='left', bg="#7F8C8D", fg="#FFFFFF",
                         font=("Helvetica", 9, "bold"), padx=10, command=top.destroy)
    b_cancel._icon_done = True
    b_cancel.pack(side='right', padx=4)
    b_ok = tk.Button(bar, text=" Delete", image=get_icon("trash", "#FFFFFF") or "", compound='left', bg="#C0392B", fg="#FFFFFF",
                     font=("Helvetica", 9, "bold"), padx=10, command=do_ok)
    b_ok._icon_done = True
    b_ok.pack(side='right', padx=4)
    top.bind("<Escape>", lambda e: top.destroy())
    try:
        top.update_idletasks()
        top.geometry("+%d+%d" % (w.winfo_rootx() + 60, w.winfo_rooty() + 120))
        top.wait_visibility()
        top.grab_set()
        b_cancel.focus_set()
    except Exception:
        pass
    top.wait_window()
    return res[0], res[1]

def _delete_tree_keep_run(path, keep_run, counter):
    """Delete path; with keep_run, files named *_run* survive (with their folders)."""
    if not keep_run or os.path.islink(path) or os.path.isfile(path):
        if keep_run and os.path.isfile(path) and "_run" in os.path.basename(path).lower():
            counter[0] += 1
            return True
        return recursive_delete(path)
    ok = True
    for f in list_dir_safe(path):
        if not _delete_tree_keep_run(os.path.join(path, f), keep_run, counter):
            ok = False
    try:
        if not list_dir_safe(path):
            os.rmdir(path)
    except Exception:
        pass
    return ok

def clean_subdirs_files():
    d_str = de_var.get().strip()
    if not d_str or not os.path.isdir(d_str):
        mb.showerror("Error", "Please enter or select a valid working directory (Dir)!")
        return
    dir_path = os.path.abspath(d_str)
    subdirs_to_delete = sorted([p for p in _cleanable_dirs() if is_owner_current_user(p)])
    run_files = []
    for sp_dir in subdirs_to_delete:
        for f in list_dir_safe(sp_dir):
            if "_run" in f.lower() and os.path.isfile(os.path.join(sp_dir, f)):
                run_files.append(os.path.join(sp_dir, f))
    level, keep_run = ask_delete_level(dir_path, subdirs_to_delete, run_files)
    if not level:
        return
    if level == "block":
        if not is_owner_current_user(dir_path):
            mb.showerror("Delete", "You are not the owner of:\n" + dir_path)
            return
        _pj = project_var.get().strip()
        bad_roots = set([os.path.abspath(x) for x in (os.path.expanduser("~"), "/", HOME_ROOT,
                                                      home_path(_pj, "HARD_MACROS") if _pj else "", home_path(_pj) if _pj else "") if x])
        if dir_path in bad_roots or len([x for x in dir_path.split(os.sep) if x]) < 3:
            mb.showerror("Delete", "Refusing to delete this folder (not a block folder):\n" + dir_path)
            return
        if not mb.askyesno("Delete whole block", "Really delete the WHOLE block folder '%s' itself (including gds)?\n\n%s"
                           % (os.path.basename(dir_path), dir_path)):
            return
        keep_run = False
        targets = [dir_path]
    else:
        if not subdirs_to_delete:
            mb.showinfo("Info", "No cleanable subdirectories found (gds excluded, owner must be current user).")
            return
        targets = subdirs_to_delete
    kept = [0]
    deleted_count = 0
    error_msgs = []
    for path in targets:
        if _delete_tree_keep_run(path, keep_run, kept):
            deleted_count += 1
        else:
            error_msgs.append(os.path.basename(path) + ": could not be fully deleted (check permissions)")
    result_msg = ("Deleted block folder." if level == "block" else "Cleaned %d subdirectories." % deleted_count)
    if keep_run:
        result_msg += "\nKept %d *_run file(s)." % kept[0]
    restored = []
    if level == "verify":
        power_tcl_src = resolve_path(var_pwr_tcl_drc.get())
        if power_tcl_src and os.path.isfile(power_tcl_src):
            for verify_folder in ("drc", "aerc"):
                if verify_folder not in [x.lower().strip('/') for x in fe.get().split()]:
                    continue
                target_dir = os.path.join(dir_path, verify_folder)
                try:
                    if not os.path.isdir(target_dir):
                        os.makedirs(target_dir)
                    shutil.copy2(power_tcl_src, os.path.join(target_dir, "power.tcl"))
                    restored.append(os.path.join(target_dir, "power.tcl"))
                except Exception as copy_error:
                    error_msgs.append(verify_folder + " power.tcl: " + safe_unicode(copy_error))
    if restored:
        result_msg += "\n\npower.tcl restored to:\n" + "\n".join(restored)
    if error_msgs:
        mb.showwarning("Deletion Result", result_msg + "\n\nIssues:\n" + "\n".join(error_msgs))
    else:
        mb.showinfo("Deletion Result", result_msg)
    log("> Delete: " + result_msg.replace("\n", " "))
    _auto_loaded_dirs.discard(dir_path)
    cache_drop_block()
    update_clean_button_visibility()
    trigger_block_health_refresh()

def update_clean_button_visibility(*args):
    try:
        btn_clean_subdirs
    except NameError:
        return
    if mode_var.get() == "auto" and check_clean_dirs_requirements():
        if not btn_clean_subdirs.winfo_ismapped():
            cb_smart.pack_forget()
            btn_clean_subdirs.pack(side='left', padx=2)
            cb_smart.pack(side='left')
        return
    btn_clean_subdirs.pack_forget()

def update_top_nav_tab_styles(active_mode):
    tab_map = {'auto': btn_nav_auto, 'text': btn_nav_text, 'laker': btn_nav_laker, 'verify': btn_nav_verify}
    for mode_key, btn in tab_map.items():
        if mode_key == active_mode:
            btn.config(bg="#2980B9", fg="#FFFFFF", relief="sunken", bd=2)
        else:
            btn.config(bg="#EAEDED", fg="#2C3E50", relief="raised", bd=1)
        recolor_button_icon(btn)

def switch_to_app_mode(target_mode):
    if target_mode not in ("auto", "text", "laker", "verify"):
        target_mode = "auto"
    set_main_terminal_layout(target_mode)
    f1.pack(fill='x', pady=2, before=frame_term)
    f2.pack(fill='x', before=frame_term)
    f3.pack(fill='x', anchor='w', before=frame_term)
    frame_cfg_content.pack(fill='both', expand=True, before=frame_term)
    is_cfg = target_mode in ("auto", "text")
    mode_var.set(target_mode)
    btn_mode.config(text={"auto": "Mode: CFG Auto", "text": "Mode: CFG Text", "laker": "Mode: Laker file", "verify": "Mode: Verify Mgmt"}[target_mode])
    if target_mode == "text":
        frame_auto.pack_forget()
        frame_preview.pack(fill='both', expand=True)
    else:
        frame_preview.pack_forget()
        frame_auto.pack(fill='both', expand=True)
    for fr in (frame_folder_comfiles, frame_fc_box, frame_embed, frame_laker_paths, frame_verify_mgmt):
        fr.pack_forget()
    if target_mode == "auto":
        frame_folder_comfiles.pack(fill='x', pady=2, padx=2)
        frame_fc_box.pack(fill='x', pady=2, padx=2)
        frame_embed.pack(fill='x', pady=2, padx=2)
    elif target_mode == "laker":
        frame_laker_paths.pack(fill='both', expand=True, pady=2, padx=2)
    elif target_mode == "verify":
        frame_verify_mgmt.pack(fill='both', expand=True, pady=2, padx=2)
    if is_cfg:
        frame_exec.pack(fill='x', pady=2, before=frame_term)
        cb_skip_overwrite.pack(side='left', padx=2)
        cb_smart.pack(side='left')
        if not btn_clean.winfo_ismapped():
            btn_clean.pack(side='right')
        btn_load_cfg.pack(side='right', padx=2)
        btn_update_undo.pack(side='right', padx=2)
        lbl_vf.pack(side='left')
        om_v.pack(side='left')
        update_in_button_visibility()
    else:
        for wdg in (frame_exec, cb_skip_overwrite, cb_smart, btn_load_cfg, btn_in, btn_update_undo, lbl_vf, om_v, btn_clean):
            wdg.pack_forget()
    on_smart_toggle()
    if target_mode == "text":
        update_preview_cfg()
    elif target_mode == "laker":
        sync_vars_from_text()
        update_laker_paths(proj_changed=False)
    elif target_mode == "verify":
        refresh_verify_mgmt_ui()
    if target_mode == "verify":
        if not lbl_auto_time_correction.winfo_ismapped():
            lbl_auto_time_correction.pack(side='left', padx=(4, 4))
    else:
        lbl_auto_time_correction.pack_forget()
    update_smart_buttons_visibility_and_state()
    update_clean_button_visibility()
    update_top_nav_tab_styles(target_mode)

def toggle_mode():
    cycle = ["auto", "text", "laker", "verify"]
    try:
        next_m = cycle[(cycle.index(mode_var.get()) + 1) % len(cycle)]
    except Exception:
        next_m = "auto"
    switch_to_app_mode(next_m)

def on_smart_toggle():
    cb_mk.pack_forget()
    cb_no_cfg.pack_forget()
    cb_run.pack_forget()
    btn_exec_orig.pack_forget()
    if mode_var.get() not in ("laker", "verify"):
        frame_smart_btns.pack(fill='x', pady=2)

def on_skip_overwrite_toggle():
    pass

def refresh_block_and_rd_options():
    p = project_var.get().strip()
    b = block_var.get().strip()
    proj_path = home_path(p, "HARD_MACROS") if p else ""
    blocks = [x for x in get_subdirs(proj_path) if x] if proj_path and os.path.isdir(proj_path) else [""]
    update_smart_option_menu(om_block_rule, block_var, blocks or [""], b)

_last_rule_key = [None]

def on_rule_change(*args):
    """Project/Block changed (debounced)."""
    update_smart_buttons_visibility_and_state()
    p = project_var.get().strip()
    b = block_var.get().strip()
    proj_path = home_path(p, "HARD_MACROS") if p else ""
    if not p:
        status_label(lbl_proj_status, "none")
        entry_proj.config(fg="black")
    elif os.path.isdir(proj_path):
        status_label(lbl_proj_status, "ok")
        entry_proj.config(fg="#1E8449")
    else:
        status_label(lbl_proj_status, "err")
        entry_proj.config(fg="#C0392B")
    if not p or not b:
        status_label(lbl_block_status, "none")
        entry_block.config(fg="black")
    else:
        block_path = os.path.join(proj_path, b)
        if not os.path.exists(block_path):
            status_label(lbl_block_status, "new", "New")
            entry_block.config(fg="#B7950B")
        else:
            owner = path_owner_or_unknown(block_path)
            if owner in (get_current_username(), "unknown"):
                status_label(lbl_block_status, "ok", "")
                entry_block.config(fg="#1E8449")
            else:
                status_label(lbl_block_status, "err", owner)
                entry_block.config(fg="#C0392B")
    refresh_block_and_rd_options()
    key = (p, b)
    block_changed = key != _last_rule_key[0]
    _last_rule_key[0] = key
    if dir_mode_var.get() == "rule":
        path = os.path.join(proj_path, b) if (p and b) else proj_path
        if de_var.get() != path:
            de_var.set(path)
    if block_changed and p and b and os.path.isdir(os.path.join(proj_path, b)):
        # New block: previously auto-filled values belong to the old block.
        var_map = {"src_path": var_src_path, "layout_path": var_layout_path, "pwr_tcl": var_pwr_tcl,
                   "pwr_tcl_drc": var_pwr_tcl_drc, "src_pri": var_src_pri, "layout_pri": var_layout_pri}
        for k in ("src_path", "layout_path", "pwr_tcl", "pwr_tcl_drc", "src_pri", "layout_pri"):
            last = _auto_values.get(k)
            cur_var = var_map[k]
            if last is not None and cur_var.get().strip() == last:
                with AutoFill():
                    cur_var.set("")
                _auto_values.pop(k, None)
    if block_changed:
        auto_load_cfg_for_dir()
    check_dir_status()
    update_auto_time_correction_from_cfg()
    if mode_var.get() == "verify":
        refresh_verify_mgmt_ui()
    trigger_block_health_refresh()

def toggle_dir_mode():
    if dir_mode_var.get() == "orig":
        dir_mode_var.set("rule")
        btn_dir_toggle.config(text="Rule")
        f_dir_orig.pack_forget()
        f_dir_rule.pack(side='left', fill='x', expand=True)
        parse_dir_path_to_rule(de_var.get().strip())
        on_rule_change()
    else:
        dir_mode_var.set("orig")
        btn_dir_toggle.config(text="Path")
        f_dir_rule.pack_forget()
        f_dir_orig.pack(side='left', fill='x', expand=True)
        check_dir_status()
    update_smart_buttons_visibility_and_state()
    trigger_block_health_refresh()
def show_help_dialog():
    help_top = tk.Toplevel(w)
    help_top.title("GUI OPEN TOOL - User Guide (SOP)")
    help_top.geometry("780x620")
    help_top.bind("<Escape>", lambda e: help_top.destroy())
    f_header = tk.Frame(help_top, bg="#2C3E50", pady=8)
    f_header.pack(fill='x')
    tk.Label(f_header, text="dvgui Verification Tool - Standard Operating Procedure", font=("Helvetica", 12, "bold"), fg="#FFFFFF", bg="#2C3E50").pack()
    tk.Label(f_header, text="[ESC closes this window | Up arrow in any entry recalls the previous input]", font=("Helvetica", 9), fg="#BDC3C7", bg="#2C3E50").pack(pady=(2, 0))
    f_tabs = tk.Frame(help_top, bg="#EAEDED", pady=3)
    f_tabs.pack(fill='x')
    f_content = tk.Frame(help_top, bg="#ECF0F1", padx=8, pady=6)
    f_content.pack(fill='both', expand=True)
    def set_tab_styles(active_btn):
        for b in (btn_tab_quick, btn_tab_capsule, btn_tab_cfg, btn_tab_laker, btn_tab_verify):
            if b == active_btn:
                b.config(bg="#2980B9", fg="#FFFFFF")
            else:
                b.config(bg="#BDC3C7", fg="#2C3E50")
    def make_scroll_canvas():
        for widget in f_content.winfo_children():
            widget.destroy()
        canv = tk.Canvas(f_content, bg="#ECF0F1", highlightthickness=0)
        sbar = tk.Scrollbar(f_content, orient="vertical", command=canv.yview)
        scroll_f = tk.Frame(canv, bg="#ECF0F1")
        canv.configure(yscrollcommand=sbar.set)
        sbar.pack(side='right', fill='y')
        canv.pack(side='left', fill='both', expand=True)
        canv_w = canv.create_window((0, 0), window=scroll_f, anchor='nw')
        scroll_f.bind("<Configure>", lambda e: canv.configure(scrollregion=canv.bbox("all")))
        canv.bind("<Configure>", lambda e: canv.itemconfig(canv_w, width=e.width))
        return scroll_f
    def render_tab_quick():
        set_tab_styles(btn_tab_quick)
        scroll_f = make_scroll_canvas()
        steps = [
            ("Step 1: Enter Project and Block (or switch to a Dir path)",
             "Type the project (e.g. n28) and block (e.g. adc_top) at the top.\n* Or press 'Rule' to switch to 'Dir' mode and paste a full working path.\n* Up arrow in any entry recalls the previous input.",
             "#2980B9"),
            ("Step 2: Press 'Smart' (one-click search)",
             "Smart finds the newest CDL netlist, GDS, power.tcl and power_trace.tcl under FROM_DESIGN and fills them in for you.\nWhile a search runs, the top bar and the status cells show 'Searching'.",
             "#27AE60"),
            ("Step 3: Check power and ground names",
             "The tool cross-checks the power (VDD/VCC) and ground (VSS/GND) nets of the CDL and the TCL files (Power Check).",
             "#D35400"),
            ("Step 4: 'mkdir & RUN dvgui ALL' (or 'mkdir dvgui' without starting dvgui)",
             "Creates drc/lvs/jump/... folders, writes dvgui.cfg and opens dvgui.\n* Auto Load: dvgui presses Load with dvgui_run.cfg (else dvgui.cfg).\n* Auto Run: dvgui also presses Run.\n* The square play button presses Run in the dvgui windows of the last one-click launch only.\n* Gear button (top right): Settings - open mode, cfg choice, speed, dvgui command.",
             "#8E44AD"),
            ("Step 5: Follow progress in the status bar at the bottom",
             "The status bar watches Calibre:\n* Yellow RUN: running (checked every 2.5 s).\n* Green 0 / PASS: clean.\n* Red ERROR / FAIL: error or violations - click the capsule to open the report.",
             "#16A085")
        ]
        for title, desc, color in steps:
            card = tk.Frame(scroll_f, bg="#FFFFFF", bd=1, relief="solid", pady=6, padx=10)
            card.pack(fill='x', pady=4)
            tk.Label(card, text=title, font=("Helvetica", 10, "bold"), fg=color, bg="#FFFFFF", anchor='w').pack(fill='x')
            tk.Label(card, text=desc, font=("Helvetica", 9), fg="#34495E", bg="#FFFFFF", anchor='w', justify='left').pack(fill='x', pady=(2, 0))
    def render_tab_capsule():
        set_tab_styles(btn_tab_capsule)
        scroll_f = make_scroll_canvas()
        capsule_guides = [
            ("Status bar position (bottom <-> top)",
             "* Default: at the bottom of the window.\n* Right-click the scan button to move it to the top, right-click again to move it back.",
             "#16A085"),
            ("Colors and labels",
             "* Yellow (RUN): Calibre is running.\n* Red (ERROR): the last log line contains ERROR.\n* Green (PASS / 0): finished without violations.\n* Red (FAIL / number): un-waived violations found.\n* Grey (--): no log yet / not run.",
             "#F39C12"),
            ("What each capsule does",
             "* DRC / ANT: opens the DB viewer (rules, Waive list).\n* LVS / JUMP: opens the report (.rep).\n* GDS: opens the GDS info and MD5 compare window.\n* scan: left-click refreshes now; right-click moves the bar.",
             "#2980B9"),
            ("Shortcuts",
             "* Up arrow: recall the previous input in any entry.\n* ESC: close this guide and the report / DB windows.\n* Tab: path completion in the terminal entry.",
             "#D35400")
        ]
        for title, desc, color in capsule_guides:
            card = tk.Frame(scroll_f, bg="#FFFFFF", bd=1, relief="solid", pady=6, padx=10)
            card.pack(fill='x', pady=4)
            tk.Label(card, text=title, font=("Helvetica", 10, "bold"), fg=color, bg="#FFFFFF", anchor='w').pack(fill='x')
            tk.Label(card, text=desc, font=("Helvetica", 9), fg="#34495E", bg="#FFFFFF", anchor='w', justify='left').pack(fill='x', pady=(2, 0))
    def render_tab_cfg():
        set_tab_styles(btn_tab_cfg)
        scroll_f = make_scroll_canvas()
        steps = [
            ("1. Project & Block", "Enter project and block names, or switch to Dir mode to type a path; the working folders are located automatically.", "#2980B9"),
            ("2. Smart Search", "Smart picks the newest CDL, GDS, power.tcl and power_trace.tcl under FROM_DESIGN.", "#27AE60"),
            ("3. Power Trace", "Power and ground net names are read from the CDL and TCL files and checked against each other.", "#D35400"),
            ("4. Setup & Execution", "mkdir & RUN dvgui ALL creates the verification folders, writes the cfg files and starts dvgui.", "#8E44AD")
        ]
        for title, desc, color in steps:
            card = tk.Frame(scroll_f, bg="#FFFFFF", bd=1, relief="solid", pady=4, padx=8)
            card.pack(fill='x', pady=4)
            tk.Label(card, text=title, font=("Helvetica", 10, "bold"), fg=color, bg="#FFFFFF", anchor='w').pack(fill='x')
            tk.Label(card, text=desc, font=("Helvetica", 9), fg="#34495E", bg="#FFFFFF", anchor='w', justify='left').pack(fill='x', pady=(1, 0))
    def render_tab_laker():
        set_tab_styles(btn_tab_laker)
        scroll_f = make_scroll_canvas()
        items = [
            ("Work Location", "Creates the standard Laker work folders: tf, lib, sch, cdl, gds, pdk.", "#16A085"),
            ("Tech Files (PDK / TF / DR / LIB)", "Auto/List pick the best match for F/P/T/C/M; cp, ln -s and opening the PDF design rules are supported.", "#2980B9"),
            ("Copy / Import SCH", "Select a source SCH folder or archive; it is extracted and imported into the design work folder.", "#E67E22")
        ]
        for title, desc, color in items:
            card = tk.Frame(scroll_f, bg="#FFFFFF", bd=1, relief="solid", pady=4, padx=8)
            card.pack(fill='x', pady=4)
            tk.Label(card, text=title, font=("Helvetica", 10, "bold"), fg=color, bg="#FFFFFF", anchor='w').pack(fill='x')
            tk.Label(card, text=desc, font=("Helvetica", 9), fg="#34495E", bg="#FFFFFF", anchor='w', justify='left').pack(fill='x', pady=(1, 0))
    def render_tab_verify():
        set_tab_styles(btn_tab_verify)
        scroll_f = make_scroll_canvas()
        status_guides = [
            ("Verify > CFG GDS (up to date)", "The verification ran after the GDS in the cfg was last changed: the report is current.", "#27AE60"),
            ("OUTDATED", "The GDS in the cfg was written again after the verification ran.", "#D35400"),
            ("NOT_RUN", "No Calibre log or finish marker was found.", "#8E44AD"),
            ("GDS Match / GDS_MISMATCH", "MD5 of the cfg Layout GDS compared with the GDS in HARD_MACROS.", "#2980B9"),
            ("Reports (LVS / JUMP / DRC)", "LVS reads calibre_lvs.rep; JUMP reads .softchk; DRC reads calibre_drc.db with waiver support.", "#16A085"),
            ("RD / Layout owner", "Owner accounts of the CDL and GDS files are shown so you know whom to contact.", "#34495E")
        ]
        for title, desc, color in status_guides:
            card = tk.Frame(scroll_f, bg="#FFFFFF", bd=1, relief="solid", pady=4, padx=8)
            card.pack(fill='x', pady=3)
            tk.Label(card, text=title, font=("Helvetica", 9, "bold"), fg=color, bg="#FFFFFF", anchor='w').pack(fill='x')
            tk.Label(card, text=desc, font=("Helvetica", 8), fg="#34495E", bg="#FFFFFF", anchor='w', justify='left').pack(fill='x', pady=(1, 0))
    btn_tab_quick = tk.Button(f_tabs, text="Quick Start (SOP)", command=render_tab_quick, font=("Helvetica", 9, "bold"), padx=6, pady=2)
    btn_tab_quick.pack(side='left', padx=2)
    btn_tab_capsule = tk.Button(f_tabs, text="Status Bar & Shortcuts", command=render_tab_capsule, font=("Helvetica", 9, "bold"), padx=6, pady=2)
    btn_tab_capsule.pack(side='left', padx=2)
    btn_tab_cfg = tk.Button(f_tabs, text="1. CFG Setup", command=render_tab_cfg, font=("Helvetica", 9, "bold"), padx=6, pady=2)
    btn_tab_cfg.pack(side='left', padx=2)
    btn_tab_laker = tk.Button(f_tabs, text="2. Laker Manager", command=render_tab_laker, font=("Helvetica", 9, "bold"), padx=6, pady=2)
    btn_tab_laker.pack(side='left', padx=2)
    btn_tab_verify = tk.Button(f_tabs, text="3. Verification Status", command=render_tab_verify, font=("Helvetica", 9, "bold"), padx=6, pady=2)
    btn_tab_verify.pack(side='left', padx=2)
    curr_m = mode_var.get()
    if curr_m == "verify":
        render_tab_verify()
    elif curr_m == "laker":
        render_tab_laker()
    else:
        render_tab_quick()


w = tk.Tk()
w.title("GUI OPEN TOOL")
w.geometry("1000x880")
w.minsize(680, 520)
dir_mode_var = tk.StringVar(value="rule")
project_var = tk.StringVar()
block_var = tk.StringVar()
rd_name_var = tk.StringVar(value="ALL")
de_var = tk.StringVar()
mode_var = tk.StringVar(value="auto")
syncing_from_text = False
sync_pri_active = False
_syncing_pri = False
var_f = tk.StringVar()
var_p = tk.StringVar()
var_t = tk.StringVar()
var_c = tk.StringVar()
var_m = tk.StringVar()
var_v = tk.StringVar(value="DISABLE")
var_fc = tk.StringVar()
var_fc_comfile = tk.StringVar()
lock_f_var = tk.IntVar(value=1)
lock_laker_var = tk.IntVar(value=0)
folder_comfile_vars = {}
preview_folder_var = tk.StringVar()
var_cold_pwr = tk.StringVar(value="?VDD? ?VCC?")
var_pwr_name = tk.StringVar(value="?VDD? ?VCC?")
var_gnd_name = tk.StringVar(value="?VGG? ?VSS? ?GND? VGL")
var_layout_path = tk.StringVar()
var_layout_pri = tk.StringVar()
var_src_path = tk.StringVar()
var_src_pri = tk.StringVar()
var_pwr_tcl = tk.StringVar()
var_pwr_tcl_drc = tk.StringVar()
var_laker_dr = tk.StringVar()
var_laker_lib = tk.StringVar()
var_laker_tf = tk.StringVar()
var_laker_udd = tk.StringVar()
var_laker_pdk = tk.StringVar()
var_laker_work_dir = tk.StringVar()
var_laker_subdirs = tk.StringVar(value="tf lib sch cdl gds pdk")
var_laker_copy_src = tk.StringVar()
var_laker_copy_dst = tk.StringVar()
var_gds_select = tk.StringVar()
use_gds_var = tk.IntVar(value=1)
skip_overwrite_var = tk.IntVar(value=0)
pwr_mode_var = tk.StringVar(value=".t")
# Project/Block typing is debounced; on_rule_change does status, verify and health refresh once.
project_var.trace('w', lambda *args: debounce("rule_change", 220, on_rule_change))
block_var.trace('w', lambda *args: debounce("rule_change", 220, on_rule_change))
project_var.trace('w', lambda *args: debounce("laker_paths", 260, lambda: update_laker_paths(proj_changed=True)))
rd_name_var.trace('w', lambda *args: (update_top_rd_status(), debounce("laker_paths", 200, lambda: update_laker_paths(proj_changed=True))))
var_f.trace('w', on_f_change)
var_p.trace('w', on_p_change)
var_t.trace('w', on_t_change)
var_c.trace('w', on_c_change)
var_m.trace('w', on_m_change)
var_v.trace('w', on_v_change)
var_fc.trace('w', on_fc_change)
var_layout_path.trace('w', lambda *args: debounce("embed_status", 160, check_embed_statuses))
var_layout_pri.trace('w', on_layout_pri_change)
var_src_path.trace('w', lambda *args: debounce("src_path", 160, on_src_path_change))
var_src_pri.trace('w', on_src_pri_change)
var_pwr_tcl.trace('w', on_pwr_trace_tcl_change)
var_pwr_tcl_drc.trace('w', on_pwr_tcl_drc_change)
var_gds_select.trace('w', on_gds_select_change)
var_laker_copy_src.trace('w', update_laker_copy_button_style)
f_top_bar = tk.Frame(w, bg="#2C3E50", pady=3, padx=4)
f_top_bar.pack(fill='x', side='top')
f_block_health = tk.Frame(w, bg="#1C2833", pady=3, padx=6)
f_block_health.pack(side='bottom', fill='x', before=f_top_bar)
lbl_bh_cell = tk.Label(f_block_health, text="[No Block]", font=("Helvetica", 9, "bold"), fg="#F4D03F", bg="#1C2833")
lbl_bh_cell.pack(side='left', padx=(2, 6))
ToolTip(lbl_bh_cell, "當前模組 Cell Name")
f_bh_badges = tk.Frame(f_block_health, bg="#1C2833")
f_bh_badges.pack(side='left', fill='x', expand=True)
_bh_position = ["bottom"]
_bh_auto_wrap = [False]
def toggle_block_health_auto_wrap(event=None):
    if 'f_bh_badges' not in globals() or not f_bh_badges.winfo_exists():
        return "break"
    _bh_auto_wrap[0] = not _bh_auto_wrap[0]
    children = list(f_bh_badges.winfo_children())
    if _bh_auto_wrap[0]:
        install_fixed_auto_wrap(f_bh_badges, padx=2, pady=1)
        refresh_fixed_auto_wrap(f_bh_badges)
        log("> Status bar wrap: ON (double-click O to turn off)")
    else:
        try:
            f_bh_badges.unbind("<Configure>")
        except Exception:
            pass
        for child in children:
            try:
                child.place_forget()
                child.pack(side='left', padx=2)
            except Exception:
                pass
        f_bh_badges.config(height=1)
        f_bh_badges.pack_propagate(True)
        log("> Status bar wrap: OFF")
    return "break"
def toggle_block_health_position(event=None):
    if 'f_block_health' not in globals() or not f_block_health.winfo_exists():
        return
    if 'f_top_bar' not in globals() or not f_top_bar.winfo_exists():
        return
    if _bh_position[0] == "bottom":
        _bh_position[0] = "top"
        f_block_health.pack_forget()
        f_block_health.pack(side='top', fill='x', before=f_top_bar)
        log("> Status bar moved to the top (right-click scan to move it back)")
    else:
        _bh_position[0] = "bottom"
        f_block_health.pack_forget()
        f_block_health.pack(side='bottom', fill='x', before=f_top_bar)
        log("> Status bar moved to the bottom (right-click scan to move it to the top)")
btn_bh_refresh = tk.Button(f_block_health, text="scan", command=on_manual_scan_click, font=("Helvetica", 8, "bold"), bg="#34495E", fg="#FFFFFF", activebackground="#1ABC9C", activeforeground="#FFFFFF", relief="flat", padx=6, pady=1)
btn_bh_refresh.pack(side='right', padx=2)
btn_bh_refresh.bind("<Button-3>", toggle_block_health_position)
btn_bh_refresh.bind("<Button-2>", toggle_block_health_position)
btn_bh_refresh.bind("<Double-Button-1>", toggle_block_health_auto_wrap)
ToolTip(btn_bh_refresh, "左鍵: 手動刷新掃描\n雙擊 O: 開啟/關閉狀態按鈕自動換行\n右鍵: 切換膠囊列位置 (最下方 ⇋ 最上方)\n(scan: 正常 | scan.: 刷新中 | O: 有結果可檢視)")
lbl_bh_summary = tk.Label(f_block_health, text="", font=("Helvetica", 8, "bold"), fg="#BDC3C7", bg="#1C2833")
lbl_bh_summary.pack(side='right', padx=6)
btn_nav_auto = tk.Button(f_top_bar, text="CFG Auto", command=lambda: switch_to_app_mode("auto"), bg="#2980B9", fg="#FFFFFF", relief="sunken", bd=2, font=("Helvetica", 9, "bold"), padx=8, pady=2)
btn_nav_auto.pack(side='left', padx=2)
ToolTip(btn_nav_auto, "切換至 CFG 自動設定與參數編輯模式")
btn_nav_text = tk.Button(f_top_bar, text="CFG Text", command=lambda: switch_to_app_mode("text"), bg="#EAEDED", fg="#2C3E50", relief="raised", bd=1, font=("Helvetica", 9, "bold"), padx=8, pady=2)
btn_nav_text.pack(side='left', padx=2)
ToolTip(btn_nav_text, "切換至 CFG 文字檔直接編輯模式")
btn_nav_laker = tk.Button(f_top_bar, text="Laker Manager", command=lambda: switch_to_app_mode("laker"), bg="#EAEDED", fg="#2C3E50", relief="raised", bd=1, font=("Helvetica", 9, "bold"), padx=8, pady=2)
btn_nav_laker.pack(side='left', padx=2)
try:
    ToolTip(btn_nav_laker, "切換至 Laker 工作環境與規則檔案管理模式")
except Exception as ex:
    log("> Laker tooltip error: " + safe_unicode(ex))
btn_nav_verify = tk.Button(f_top_bar, text="Verify Dashboard", command=lambda: switch_to_app_mode("verify"), bg="#EAEDED", fg="#2C3E50", relief="raised", bd=1, font=("Helvetica", 9, "bold"), padx=8, pady=2)
btn_nav_verify.pack(side='left', padx=2)
ToolTip(btn_nav_verify, "切換至全專案驗證狀態總覽面板")
lbl_nav_loading = tk.Label(f_top_bar, text="", font=("Helvetica", 9, "bold"), fg="#F39C12", bg="#2C3E50")
lbl_nav_loading.pack(side='left', padx=6)
btn_help = tk.Button(f_top_bar, text="?", command=show_help_dialog, bg="#E67E22", fg="#FFFFFF", font=("Helvetica", 9, "bold"), width=3, pady=2)
btn_help.pack(side='right', padx=2)
btn_settings = tk.Button(f_top_bar, text="", command=open_settings_dialog, bg="#34495E", fg="#FFFFFF", pady=2)
decorate_button(btn_settings, "gear", True)
btn_settings.pack(side='right', padx=2)
ToolTip(btn_settings, u"設定：Auto Load/Run、開啟方式、cfg 選擇、速度、dvgui 指令")
ToolTip(btn_help, "工具使用說明與狀態定義手冊")
lbl_top_rd = tk.Label(f_top_bar, text="", fg="#BDC3C7", bg="#2C3E50", font=("Helvetica", 9, "bold"))
# lbl_top_rd.pack(side='right', padx=5)  # RD display removed
f1 = tk.Frame(w)
f1.pack(fill='x', pady=2)
btn_dir_toggle = tk.Button(f1, text="Rule", command=toggle_dir_mode, width=10)
btn_dir_toggle.pack(side='left', padx=2)
ToolTip(btn_dir_toggle, "切換路徑輸入或專案規則輸入")
f_dir_cards = tk.Frame(f1)
f_dir_cards.pack(side='left', fill='x', expand=True)
f_dir_orig = tk.Frame(f_dir_cards)
lbl_dir = tk.Label(f_dir_orig, text="Dir:")
lbl_dir.pack(side='left')
ToolTip(lbl_dir, "工作目錄路徑")
tk.Button(f_dir_orig, text="...", command=lambda: brw_dir(de_var)).pack(side='right')
lbl_dir_status = tk.Label(f_dir_orig, text="", font=("Helvetica", 10, "bold"), width=6)
lbl_dir_status.pack(side='right', padx=5)
de = tk.Entry(f_dir_orig, textvariable=de_var)
de.pack(side='left', fill='x', expand=True)
de.bind("<KeyRelease>", on_key_release_dir)
attach_tab_completion(de, auto_complete_path)
attach_entry_history(de, de_var, "dir", lambda: on_key_release_dir(None))
f_dir_rule = tk.Frame(f_dir_cards)
lbl_p = tk.Label(f_dir_rule, text="Project:")
lbl_p.pack(side='left')
ToolTip(lbl_p, "專案名稱")
entry_proj = tk.Entry(f_dir_rule, textvariable=project_var, width=10)
entry_proj.pack(side='left', fill='x', expand=True, padx=(0, 2))
attach_tab_completion(entry_proj, auto_complete_proj)
attach_entry_history(entry_proj, project_var, "project")
lbl_proj_status = tk.Label(f_dir_rule, text="", width=2, font=("Helvetica", 10, "bold"))
lbl_proj_status.pack(side='left')
lbl_b = tk.Label(f_dir_rule, text="Block:")
lbl_b.pack(side='left')
ToolTip(lbl_b, "模組名稱")
entry_block = tk.Entry(f_dir_rule, textvariable=block_var, width=12)
entry_block.pack(side='left', fill='x', expand=True, padx=(0, 2))
attach_tab_completion(entry_block, auto_complete_block)
attach_entry_history(entry_block, block_var, "block")
om_block_rule = tk.OptionMenu(f_dir_rule, block_var, "")
om_block_rule.pack(side='left', padx=(0, 2))
# RD dropdown removed by user request
lbl_block_status = tk.Label(f_dir_rule, text="", font=("Helvetica", 10, "bold"), anchor='w')
lbl_block_status.pack(side='right', padx=2)
dir_mode_var.set("rule")
f_dir_rule.pack(side='left', fill='x', expand=True)
f2 = tk.Frame(w)
f2.pack(fill='x')
tk.Label(f2, text="Folders:").pack(side='left')
btn_def_folders = tk.Button(f2, text="Default", command=set_def_folders)
btn_def_folders.pack(side='right')
ToolTip(btn_def_folders, "重設為預設驗證資料夾清單")
fe = tk.Entry(f2)
fe.pack(side='left', fill='x', expand=True)
fe.bind("<KeyRelease>", lambda e: (update_dynamic_folder_ui(), update_clean_button_visibility()))
attach_entry_history(fe, None, "folders", lambda: (update_dynamic_folder_ui(), update_clean_button_visibility()))
f3 = tk.Frame(w)
f3.pack(fill='x', anchor='w')
btn_mode = tk.Button(f3, text="Mode: CFG Auto", command=toggle_mode)
# The tab bar already switches modes; the old cycling button is kept hidden.
lbl_auto_time_correction = tk.Label(f3, text="  Time fix: auto", fg="#8A8A8A", font=("Helvetica", 8))
# Time fix 僅在 Verify Dashboard 顯示，由 switch_to_app_mode() 控制 pack/forget。
ToolTip(lbl_auto_time_correction, "自動依目前 Block 最新更新的 dvgui_run.cfg 校正本機與驗證主機時間差")
ToolTip(btn_mode, "切換自動設定、文字編輯、Laker檔案管理或驗證管理模式")
cb_skip_overwrite = tk.Checkbutton(f3, text="Skip Overwrite", variable=skip_overwrite_var, command=on_skip_overwrite_toggle)
cb_skip_overwrite.pack(side='left', padx=2)
smart_var = tk.IntVar(value=1)
btn_clean_subdirs = tk.Button(f3, text="Delete Dirs", command=clean_subdirs_files, bg="#C0392B", fg="#FFFFFF", activebackground="#C0392B", activeforeground="#FFFFFF")
ToolTip(btn_clean_subdirs, "刪除 Dir 目錄下所有子資料夾（gds 除外，且持有人為本人）的檔案與目錄")
cb_smart = tk.Checkbutton(f3, text="Auto Smart", variable=smart_var, command=on_smart_toggle)
cb_smart.pack(side='left')
auto_load_cfg_var = tk.IntVar(value=1 if setting("auto_load") else 0)
cb_auto_load = tk.Checkbutton(f3, text="Auto Load", variable=auto_load_cfg_var)
cb_auto_load.pack(side='left')
auto_run_var = tk.IntVar(value=1 if setting("auto_run") else 0)
def _remember_auto_flags():
    TOOL_SETTINGS["auto_load"] = auto_load_cfg_var.get()
    TOOL_SETTINGS["auto_run"] = auto_run_var.get()
    save_tool_settings()
cb_auto_load.config(command=_remember_auto_flags)
cb_auto_run = tk.Checkbutton(f3, text="Auto Run", variable=auto_run_var, command=_remember_auto_flags)
cb_auto_run.pack(side='left')
ToolTip(cb_auto_run, u"dvgui 自動 Load 完成後，接著自動按 Run")
ToolTip(cb_auto_load, u"dvgui 視窗開啟後自動按 Load 載入 dvgui_run.cfg (沒有則 dvgui.cfg)；切換 Block 時本工具也自動匯入")
ToolTip(cb_smart, "路徑變動時是否自動智慧掃描並填入參數")
mk_var = tk.IntVar(value=1)
cb_mk = tk.Checkbutton(f3, text="Add Dir", variable=mk_var)
no_cfg_var = tk.IntVar(value=0)
cb_no_cfg = tk.Checkbutton(f3, text="Skip CFG", variable=no_cfg_var)
run_var = tk.IntVar(value=1)
cb_run = tk.Checkbutton(f3, text="Run dvgui", variable=run_var)
btn_update_undo = tk.Button(f3, text="Re-detect", command=on_update_undo_click)
btn_update_undo.pack(side='right', padx=2)
ToolTip(btn_update_undo, "更新或還原先前的設定")
btn_top_smart = tk.Button(f3, text="Smart", command=on_smart_button_trigger)
ToolTip(btn_top_smart, "自動搜尋並填入對應的設計檔案")
btn_load_cfg = tk.Button(f3, text="Load .cfg", command=load_cfg_file)
btn_load_cfg.pack(side='right', padx=2)
ToolTip(btn_load_cfg, "從外部檔案載入設定檔")
btn_in = tk.Button(f3, text="Import CFG", command=load_in_cfg, bg="#8E44AD", fg="#FFFFFF", activebackground="#8E44AD", activeforeground="#FFFFFF")
ToolTip(btn_in, "載入現有資料夾內的設定檔")
btn_clean = tk.Button(f3, text="Reset", command=set_def_cfg)
btn_top_smart.config(padx=4)
for _b, _ic in ((btn_update_undo, "refresh"), (btn_load_cfg, "file"), (btn_in, "import"), (btn_clean, "eraser")):
    decorate_button(_b, _ic, False)
    _b.config(padx=4)
btn_update_undo._icon_by_text = {"Undo": "undo", "Re-detect": "refresh"}
btn_clean.pack(side='right')
ToolTip(btn_clean, "清除並重設所有設定值")
frame_cfg_content = tk.Frame(w)
frame_cfg_content.pack(fill='both', expand=True)
frame_preview = tk.Frame(frame_cfg_content)
frame_prev_top = tk.Frame(frame_preview)
frame_prev_top.pack(fill='x', anchor='e')
tk.Label(frame_prev_top, text="Preview Target:").pack(side='left')
om_preview = tk.OptionMenu(frame_prev_top, preview_folder_var, "")
om_preview.pack(side='left')
preview_folder_var.trace('w', update_preview_cfg)
tc = tk.Text(frame_preview, height=12)
tc.pack(fill='both', expand=True)
frame_auto = tk.Frame(frame_cfg_content)
frame_auto.pack(fill='both', expand=True)
frame_folder_comfiles = tk.LabelFolder(frame_auto, text="Folder ComFiles") if hasattr(tk, 'LabelFolder') else tk.LabelFrame(frame_auto, text="Folder ComFiles")
frame_folder_comfiles.pack(fill='x', pady=2, padx=2)
f_basic = tk.Frame(frame_folder_comfiles)
f_basic.pack(fill='x', pady=2, side='top')
lbl_f = tk.Label(f_basic, text="F:")
lbl_f.pack(side='left')
ToolTip(lbl_f, "晶圓代工廠")
om_f = tk.OptionMenu(f_basic, var_f, "")
om_f.pack(side='left')
tk.Checkbutton(f_basic, text="lock", variable=lock_f_var, command=on_lock_toggle).pack(side='left')
lbl_pf = tk.Label(f_basic, text=" P:")
lbl_pf.pack(side='left')
ToolTip(lbl_pf, "製程節點")
om_p = tk.OptionMenu(f_basic, var_p, "")
om_p.pack(side='left')
lbl_tf = tk.Label(f_basic, text=" T:")
lbl_tf.pack(side='left')
ToolTip(lbl_tf, "製程類型")
om_t = tk.OptionMenu(f_basic, var_t, "")
om_t.pack(side='left')
lbl_cf = tk.Label(f_basic, text=" C:")
lbl_cf.pack(side='left')
ToolTip(lbl_cf, "環境條件")
om_c = tk.OptionMenu(f_basic, var_c, "")
om_c.pack(side='left')
lbl_mf = tk.Label(f_basic, text=" M:")
lbl_mf.pack(side='left')
ToolTip(lbl_mf, "金屬層數")
om_m = tk.OptionMenu(f_basic, var_m, "")
om_m.pack(side='left')
lbl_vf = tk.Label(f_basic, text=" V:")
lbl_vf.pack(side='left')
ToolTip(lbl_vf, "虛擬連接")
om_v = tk.OptionMenu(f_basic, var_v, "DISABLE", "ENABLE")
om_v.pack(side='left')
frame_fc_box = tk.LabelFrame(frame_auto, text="FocalCheck Settings")
frame_fc_box.pack(fill='x', pady=2, padx=2)
tk.Label(frame_fc_box, text="FC:").pack(side='left')
om_fc = tk.OptionMenu(frame_fc_box, var_fc, "")
om_fc.pack(side='left')
tk.Label(frame_fc_box, text=" Focal comFile:").pack(side='left')
om_fc_cf = tk.OptionMenu(frame_fc_box, var_fc_comfile, "")
om_fc_cf.pack(side='left', fill='x', expand=True)
frame_embed = tk.LabelFrame(frame_auto, text="EMBED Parameters")
frame_embed.pack(fill='x', pady=2, padx=2)
r8 = tk.Frame(frame_embed)
r8.pack(fill='x', pady=1)
tk.Label(r8, text="power_trace.tcl:", width=18, anchor='w').pack(side='left')
lbl_pwr_tcl_status = tk.Label(r8, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_pwr_tcl_status.pack(side='right', padx=2)
tk.Button(r8, text="...", command=lambda: brw_file(var_pwr_tcl)).pack(side='right')
btn_select_pwr_tcl = tk.Button(r8, text="List", command=lambda: popup_select_candidate_tcl(var_pwr_tcl, "Select power_trace.tcl"), font=("Helvetica", 8), width=2)
btn_select_pwr_tcl.pack(side='right', padx=2)
ToolTip(btn_select_pwr_tcl, "從專案與 RD 目錄中選擇 power_trace.tcl；若未找到可再瀏覽其他 .tcl 檔案")
btn_view_pwr_tcl = tk.Button(r8, text="View", command=lambda: view_file_content(var_pwr_tcl.get(), "View power_trace.tcl"))
btn_view_pwr_tcl.pack(side='right', padx=2)
ToolTip(btn_view_pwr_tcl, "預覽電源軌跡檔案內容")
entry_pwr_tcl = tk.Entry(r8, textvariable=var_pwr_tcl)
entry_pwr_tcl.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_pwr_tcl, auto_complete_path)
r9 = tk.Frame(frame_embed)
r9.pack(fill='x', pady=1)
tk.Label(r9, text="power.tcl(drc aercuse):", width=18, anchor='w').pack(side='left')
lbl_pwr_tcl_drc_status = tk.Label(r9, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_pwr_tcl_drc_status.pack(side='right', padx=2)
tk.Button(r9, text="...", command=lambda: brw_file(var_pwr_tcl_drc)).pack(side='right')
btn_select_pwr_tcl_drc = tk.Button(r9, text="List", command=lambda: popup_select_candidate_tcl(var_pwr_tcl_drc, "Select power.tcl"), font=("Helvetica", 8), width=2)
btn_select_pwr_tcl_drc.pack(side='right', padx=2)
ToolTip(btn_select_pwr_tcl_drc, "從專案與 RD 目錄中選擇 power.tcl；若未找到可再瀏覽其他 .tcl 檔案")
btn_view_pwr_tcl_drc = tk.Button(r9, text="View", command=lambda: view_file_content(var_pwr_tcl_drc.get(), "View power.tcl"))
btn_view_pwr_tcl_drc.pack(side='right', padx=2)
ToolTip(btn_view_pwr_tcl_drc, "預覽電源設計檔案內容")
entry_pwr_tcl_drc = tk.Entry(r9, textvariable=var_pwr_tcl_drc)
entry_pwr_tcl_drc.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_pwr_tcl_drc, auto_complete_path)
f_pwr_group = tk.Frame(frame_embed)
f_pwr_group.pack(fill='x', pady=1)
f_pwr_entries = tk.Frame(f_pwr_group)
f_pwr_entries.pack(side='left', fill='x', expand=True)
r1 = tk.Frame(f_pwr_entries)
r1.pack(fill='x', pady=1)
tk.Label(r1, text="COLD power:", width=18, anchor='w').pack(side='left')
tk.Entry(r1, textvariable=var_cold_pwr).pack(side='left', fill='x', expand=True)
r2 = tk.Frame(f_pwr_entries)
r2.pack(fill='x', pady=1)
tk.Label(r2, text="POWERNAME:", width=18, anchor='w').pack(side='left')
tk.Entry(r2, textvariable=var_pwr_name).pack(side='left', fill='x', expand=True)
r3 = tk.Frame(f_pwr_entries)
r3.pack(fill='x', pady=1)
tk.Label(r3, text="GROUND NAME:", width=18, anchor='w').pack(side='left')
tk.Entry(r3, textvariable=var_gnd_name).pack(side='left', fill='x', expand=True)
f_pwr_btns = tk.Frame(f_pwr_group)
f_pwr_btns.pack(side='right', fill='y', padx=(5, 0))
btn_pwr_check = tk.Button(f_pwr_btns, text="Power Check", command=open_power_check_window, bg="#4A7C59", fg="#FFFFFF", activebackground="#4A7C59", activeforeground="#FFFFFF", width=18)
btn_pwr_check.pack(side='top', fill='x', pady=1)
ToolTip(btn_pwr_check, "開啟電源與地線校驗視窗")
btn_pwr_smart = tk.Button(f_pwr_btns, text="Pwr: power_trace.tcl", command=on_smart_pwr_click, bg="#5C7A95", fg="#FFFFFF", activebackground="#5C7A95", activeforeground="#FFFFFF", width=18)
btn_pwr_smart.pack(side='bottom', fill='x', pady=1)
ToolTip(btn_pwr_smart, "切換電源名稱來源檔案或重設")
r4 = tk.Frame(frame_embed)
r4.pack(fill='x', pady=1)
lbl_lp_title = tk.Label(r4, text="LAYOUT PATH:", width=18, anchor='w')
lbl_lp_title.pack(side='left')
ToolTip(lbl_lp_title, "實體佈局 GDS 檔案或其所在目錄路徑")
lbl_layout_status = tk.Label(r4, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_layout_status.pack(side='right', padx=2)
btn_brw_layout = tk.Button(r4, text="...", command=brw_layout_path)
btn_brw_layout.pack(side='right')
cb_use_gds = tk.Checkbutton(r4, text="GDS Menu", variable=use_gds_var, command=toggle_gds_menu)
cb_use_gds.pack(side='right', padx=2)
om_gds = tk.OptionMenu(r4, var_gds_select, "")
entry_layout_path = tk.Entry(r4, textvariable=var_layout_path)
attach_tab_completion(entry_layout_path, auto_complete_path)
attach_entry_history(entry_layout_path, var_layout_path, "layout_path")
toggle_gds_menu()
r5 = tk.Frame(frame_embed)
r5.pack(fill='x', pady=1)
lbl_lpri_title = tk.Label(r5, text="LAYOUT PRIMARY:", width=18, anchor='w')
lbl_lpri_title.pack(side='left')
ToolTip(lbl_lpri_title, "實體佈局 GDS 之頂層單元名稱")
btn_sync_pri = tk.Button(r5, text="Sync", command=toggle_sync_pri)
btn_sync_pri.pack(side='right', padx=2)
ToolTip(btn_sync_pri, "同步網表與佈局的頂層單元名稱")
tk.Entry(r5, textvariable=var_layout_pri).pack(side='left', fill='x', expand=True)
r6 = tk.Frame(frame_embed)
r6.pack(fill='x', pady=1)
lbl_sp_title = tk.Label(r6, text="SOURCE PATH:", width=18, anchor='w')
lbl_sp_title.pack(side='left')
ToolTip(lbl_sp_title, "電路原理圖邏輯網表檔案路徑")
lbl_src_status = tk.Label(r6, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_src_status.pack(side='right', padx=2)
tk.Button(r6, text="...", command=brw_src_path).pack(side='right')
btn_view_src = tk.Button(r6, text="View", command=lambda: view_file_content(var_src_path.get(), "View Source"))
btn_view_src.pack(side='right', padx=2)
ToolTip(btn_view_src, "預覽網表內容")
btn_fetch_src = tk.Button(r6, text="Auto", command=auto_fetch_newest_sp)
btn_fetch_src.pack(side='right', padx=2)
ToolTip(btn_fetch_src, "自動選取最新的網表檔案")
entry_src_path = tk.Entry(r6, textvariable=var_src_path)
entry_src_path.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_src_path, auto_complete_path)
attach_entry_history(entry_src_path, var_src_path, "src_path")
r7 = tk.Frame(frame_embed)
r7.pack(fill='x', pady=1)
lbl_spri_title = tk.Label(r7, text="SOURCE PRIMARY:", width=18, anchor='w')
lbl_spri_title.pack(side='left')
ToolTip(lbl_spri_title, "電路網表之頂層電路名稱")
lbl_src_pri_status = tk.Label(r7, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_src_pri_status.pack(side='right', padx=2)
btn_get_cell = tk.Button(r7, text="Get Cell", command=open_cell_picker)
btn_get_cell.pack(side='right')
ToolTip(btn_get_cell, "從網表分析並選擇電路單元")
btn_fill_top = tk.Button(r7, text="Auto", command=lambda: fill_top_cell(force=True))
btn_fill_top.pack(side='right', padx=2)
ToolTip(btn_fill_top, "自動分析並填入最上層單元名稱")
tk.Entry(r7, textvariable=var_src_pri).pack(side='left', fill='x', expand=True)
frame_laker_paths = tk.LabelFrame(frame_auto, text="Laker File Manager")
f_laker_personal = tk.LabelFrame(frame_laker_paths, text="Create Personal Directories")
f_laker_personal.pack(fill='x', pady=2, padx=4)
r_p1 = tk.Frame(f_laker_personal)
r_p1.pack(fill='x', pady=1)
tk.Label(r_p1, text="Work Location:", width=12, anchor='w').pack(side='left')
lbl_work_dir_status = tk.Label(r_p1, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_work_dir_status.pack(side='right', padx=2)
btn_k_wdir = tk.Button(r_p1, text="K", command=lambda: open_konqueror_at(var_laker_work_dir.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_wdir.pack(side='right', padx=(0, 2))
ToolTip(btn_k_wdir, "使用 Konqueror 開啟工作目錄")
btn_t_wdir = tk.Button(r_p1, text="T", command=lambda: open_terminal_at(var_laker_work_dir.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_wdir.pack(side='right', padx=(0, 2))
ToolTip(btn_t_wdir, "使用終端機開啟工作目錄")
btn_brw_wdir = tk.Button(r_p1, text="...", command=lambda: brw_dir(var_laker_work_dir))
btn_brw_wdir.pack(side='right', padx=(0, 2))
ToolTip(btn_brw_wdir, "選擇個人工作主目錄")
entry_laker_work_dir = tk.Entry(r_p1, textvariable=var_laker_work_dir)
entry_laker_work_dir.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_laker_work_dir, auto_complete_path)
r_p2 = tk.Frame(f_laker_personal)
r_p2.pack(fill='x', pady=1)
tk.Label(r_p2, text="Folders:", width=12, anchor='w').pack(side='left')
btn_create_dirs = tk.Button(r_p2, text="Create Folders", command=create_laker_personal_dirs, bg="#27AE60", fg="#FFFFFF", font=("Helvetica", 9, "bold"))
btn_create_dirs.pack(side='right')
btn_create_dirs._tooltip = ToolTip(btn_create_dirs, "自動建立個人工作資料夾")
entry_subdirs = tk.Entry(r_p2, textvariable=var_laker_subdirs)
entry_subdirs.pack(side='left', fill='x', expand=True, padx=(0, 2))
f_laker_refs_hdr = tk.Frame(frame_laker_paths)
f_laker_refs_hdr.pack(fill='x', padx=4, pady=(2, 0))
f_laker_refs = tk.LabelFrame(f_laker_refs_hdr, text="System Rules & Paths")
f_laker_refs.pack(fill='x', expand=True)
cb_lock_laker = tk.Checkbutton(f_laker_refs, text="Lock Values", variable=lock_laker_var)
cb_lock_laker.pack(anchor='e', padx=5)
r_laker_dr = tk.Frame(f_laker_refs)
r_laker_dr.pack(fill='x', pady=2, padx=2)
tk.Label(r_laker_dr, text="DR Path:", width=12, anchor='w').pack(side='left')
lbl_dr_status = tk.Label(r_laker_dr, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_dr_status.pack(side='right', padx=2)
btn_k_dr = tk.Button(r_laker_dr, text="K", command=lambda: open_konqueror_at(var_laker_dr.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_dr.pack(side='right', padx=(0, 2))
ToolTip(btn_k_dr, "使用 Konqueror 開啟 DR 路徑")
btn_t_dr = tk.Button(r_laker_dr, text="T", command=lambda: open_terminal_at(var_laker_dr.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_dr.pack(side='right', padx=(0, 2))
ToolTip(btn_t_dr, "開啟終端機並前往設計規則路徑")
btn_brw_dr = tk.Button(r_laker_dr, text="...", command=lambda: brw_dir(var_laker_dr))
btn_brw_dr.pack(side='right', padx=(0, 2))
btn_list_dr = tk.Button(r_laker_dr, text="List", command=lambda: pick_laker_candidate("dr", var_laker_dr, "Select DR folder"))
btn_list_dr.pack(side='right', padx=(0, 2))
ToolTip(btn_list_dr, u"列出符合 F/P/T/C/M 條件的 DR 資料夾 (依符合度排序)")
btn_pdf_dr = tk.Button(r_laker_dr, text="pdf", command=lambda: open_pdf_picker(var_laker_dr), bg="#D35400", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_pdf_dr.pack(side='right', padx=(0, 2))
ToolTip(btn_pdf_dr, "選擇並開啟設計規則目錄下的 PDF 文件")
entry_laker_dr = tk.Entry(r_laker_dr, textvariable=var_laker_dr)
entry_laker_dr.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_laker_dr, auto_complete_path)
r_laker_tf = tk.Frame(f_laker_refs)
r_laker_tf.pack(fill='x', pady=2, padx=2)
f_tf_lbl = tk.Frame(r_laker_tf)
f_tf_lbl.pack(side='left')
btn_ls_tf = tk.Button(f_tf_lbl, text="ls", command=lambda: show_dir_status('tf'), font=("Helvetica", 8), bg="#34495E", fg="white", padx=2, pady=0)
btn_ls_tf.pack(side='left', padx=2)
ToolTip(btn_ls_tf, "列出技術檔案目錄下的檔案")
tk.Label(f_tf_lbl, text="TF Path:", width=9, anchor='w').pack(side='left')
lbl_tf_status = tk.Label(r_laker_tf, text="", font=("Helvetica", 10, "bold"), width=6)
lbl_tf_status.pack(side='right', padx=2)
btn_k_tf = tk.Button(r_laker_tf, text="K", command=lambda: open_konqueror_at(var_laker_tf.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_tf.pack(side='right', padx=(0, 2))
ToolTip(btn_k_tf, "使用 Konqueror 開啟 TF 路徑")
btn_t_tf = tk.Button(r_laker_tf, text="T", command=lambda: open_terminal_at(var_laker_tf.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_tf.pack(side='right', padx=(0, 2))
ToolTip(btn_t_tf, "開啟終端機並前往技術檔案路徑")
btn_brw_tf = tk.Button(r_laker_tf, text="...", command=lambda: brw_file(var_laker_tf))
btn_brw_tf.pack(side='right', padx=(0, 2))
btn_newest_tf = tk.Button(r_laker_tf, text="List", command=lambda: pick_laker_candidate("tf", var_laker_tf, "Select TF file"))
btn_newest_tf.pack(side='right', padx=(0, 2))
ToolTip(btn_newest_tf, u"列出符合 F/P/T/C/M 條件的 TF 檔 (依符合度排序)")
btn_cp_tf = tk.Button(r_laker_tf, text="cp", command=lambda: execute_laker_action(var_laker_tf, "cp", "tf"), bg="#E67E22", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_cp_tf.pack(side='right', padx=(0, 2))
ToolTip(btn_cp_tf, "強制複製檔案或捷徑至技術檔案資料夾")
btn_ln_tf = tk.Button(r_laker_tf, text="ln -s", command=lambda: execute_laker_action(var_laker_tf, "ln", "tf"), bg="#2980B9", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_ln_tf.pack(side='right', padx=(0, 2))
ToolTip(btn_ln_tf, "強制建立符號連結至技術檔案資料夾")
entry_laker_tf = tk.Entry(r_laker_tf, textvariable=var_laker_tf)
entry_laker_tf.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_laker_tf, auto_complete_path)
r_laker_udd = tk.Frame(f_laker_refs)
r_laker_udd.pack(fill='x', pady=2, padx=2)
tk.Label(r_laker_udd, text="UDD Path:", width=12, anchor='w').pack(side='left')
lbl_udd_status = tk.Label(r_laker_udd, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_udd_status.pack(side='right', padx=2)
btn_k_udd = tk.Button(r_laker_udd, text="K", command=lambda: open_konqueror_at(var_laker_udd.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_udd.pack(side='right', padx=(0, 2))
ToolTip(btn_k_udd, "使用 Konqueror 開啟 UDD 路徑")
btn_t_udd = tk.Button(r_laker_udd, text="T", command=lambda: open_terminal_at(var_laker_udd.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_udd.pack(side='right', padx=(0, 2))
ToolTip(btn_t_udd, "開啟終端機並前往 UDD 路徑")
btn_brw_udd = tk.Button(r_laker_udd, text="...", command=lambda: brw_file(var_laker_udd))
btn_brw_udd.pack(side='right', padx=(0, 2))
entry_laker_udd = tk.Entry(r_laker_udd, textvariable=var_laker_udd)
entry_laker_udd.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_laker_udd, auto_complete_path)
r_laker_pdk = tk.Frame(f_laker_refs)
r_laker_pdk.pack(fill='x', pady=2, padx=2)
f_pdk_lbl = tk.Frame(r_laker_pdk)
f_pdk_lbl.pack(side='left')
btn_ls_pdk = tk.Button(f_pdk_lbl, text="ls", command=lambda: show_dir_status('pdk'), font=("Helvetica", 8), bg="#34495E", fg="white", padx=2, pady=0)
btn_ls_pdk.pack(side='left', padx=2)
ToolTip(btn_ls_pdk, "列出 PDK 目錄下的檔案")
tk.Label(f_pdk_lbl, text="PDK Path:", width=9, anchor='w').pack(side='left')
lbl_pdk_status = tk.Label(r_laker_pdk, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_pdk_status.pack(side='right', padx=2)
btn_k_pdk = tk.Button(r_laker_pdk, text="K", command=lambda: open_konqueror_at(var_laker_pdk.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_pdk.pack(side='right', padx=(0, 2))
ToolTip(btn_k_pdk, "使用 Konqueror 開啟 PDK 路徑")
btn_t_pdk = tk.Button(r_laker_pdk, text="T", command=lambda: open_terminal_at(var_laker_pdk.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_pdk.pack(side='right', padx=(0, 2))
ToolTip(btn_t_pdk, "開啟終端機並前往 PDK 路徑")
btn_icfb_pdk = tk.Button(r_laker_pdk, text="icfb &", command=lambda: confirm_laker_command(get_personal_project_subdir("pdk"), "icfb &", "Confirm icfb Command"), bg="#6C3483", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_icfb_pdk.pack(side='right', padx=(0, 2))
ToolTip(btn_icfb_pdk, "在個人專案的 PDK 資料夾執行 icfb &；執行前可修改指令或只開 Terminal")
btn_brw_pdk = tk.Button(r_laker_pdk, text="...", command=lambda: brw_file(var_laker_pdk))
btn_brw_pdk.pack(side='right', padx=(0, 2))
btn_list_pdk = tk.Button(r_laker_pdk, text="List", command=lambda: pick_laker_candidate("pdk", var_laker_pdk, "Select PDK"))
btn_list_pdk.pack(side='right', padx=(0, 2))
ToolTip(btn_list_pdk, u"列出符合 F/P/T/C/M 條件的 PDK (依符合度排序)")
btn_cp_pdk = tk.Button(r_laker_pdk, text="cp", command=lambda: execute_laker_action(var_laker_pdk, "cp", "pdk"), bg="#E67E22", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_cp_pdk.pack(side='right', padx=(0, 2))
ToolTip(btn_cp_pdk, "強制複製檔案或捷徑至 PDK 資料夾")
btn_ln_pdk = tk.Button(r_laker_pdk, text="ln -s", command=lambda: execute_laker_action(var_laker_pdk, "ln", "pdk"), bg="#2980B9", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_ln_pdk.pack(side='right', padx=(0, 2))
ToolTip(btn_ln_pdk, "強制建立符號連結至 PDK 資料夾")
entry_laker_pdk = tk.Entry(r_laker_pdk, textvariable=var_laker_pdk)
entry_laker_pdk.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_laker_pdk, auto_complete_path)
r_laker_lib = tk.Frame(f_laker_refs)
r_laker_lib.pack(fill='x', pady=2, padx=2)
tk.Label(r_laker_lib, text="LIB Path:", width=12, anchor='w').pack(side='left')
lbl_lib_status = tk.Label(r_laker_lib, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_lib_status.pack(side='right', padx=2)
btn_k_lib = tk.Button(r_laker_lib, text="K", command=lambda: open_konqueror_at(var_laker_lib.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_lib.pack(side='right', padx=(0, 2))
ToolTip(btn_k_lib, "使用 Konqueror 開啟 LIB 路徑")
btn_t_lib = tk.Button(r_laker_lib, text="T", command=lambda: open_terminal_at(var_laker_lib.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_lib.pack(side='right', padx=(0, 2))
ToolTip(btn_t_lib, "開啟終端機並前往元件庫路徑")
btn_laker3_lib = tk.Button(r_laker_lib, text="laker3 &", command=lambda: confirm_laker_command(resolve_path(var_laker_lib.get()), "laker3 &", "Confirm laker3 Command"), bg="#6C3483", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_laker3_lib.pack(side='right', padx=(0, 2))
ToolTip(btn_laker3_lib, "在 LIB 資料夾執行 laker3 &；執行前可修改指令或只開 Terminal")
btn_brw_lib = tk.Button(r_laker_lib, text="...", command=lambda: brw_file(var_laker_lib))
btn_brw_lib.pack(side='right', padx=(0, 2))
entry_laker_lib = tk.Entry(r_laker_lib, textvariable=var_laker_lib)
entry_laker_lib.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_laker_lib, auto_complete_path)
f_laker_copy = tk.LabelFrame(frame_laker_paths, text="Copy / Import Design Files")
f_laker_copy.pack(fill='x', pady=2, padx=4)
r_c1 = tk.Frame(f_laker_copy)
r_c1.pack(fill='x', pady=1)
tk.Label(r_c1, text="SCH:", width=12, anchor='w').pack(side='left')
lbl_copy_src_status = tk.Label(r_c1, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_copy_src_status.pack(side='right', padx=2)
btn_k_csrc = tk.Button(r_c1, text="K", command=lambda: open_konqueror_at(var_laker_copy_src.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_csrc.pack(side='right', padx=(0, 2))
ToolTip(btn_k_csrc, "使用 Konqueror 開啟 SCH 來源路徑")
btn_t_csrc = tk.Button(r_c1, text="T", command=lambda: open_terminal_at(var_laker_copy_src.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_csrc.pack(side='right', padx=(0, 2))
ToolTip(btn_t_csrc, "開啟終端機並前往電路圖來源路徑")
btn_brw_csrc = tk.Button(r_c1, text="...", command=brw_sch_copy_source)
btn_brw_csrc.pack(side='right', padx=(0, 2))
entry_csrc = tk.Entry(r_c1, textvariable=var_laker_copy_src)
entry_csrc.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_csrc, auto_complete_path)
r_c2 = tk.Frame(f_laker_copy)
r_c2.pack(fill='x', pady=1)
tk.Label(r_c2, text="Destination:", width=12, anchor='w').pack(side='left')
lbl_copy_dst_status = tk.Label(r_c2, text="", font=("Helvetica", 10, "bold"), width=5)
lbl_copy_dst_status.pack(side='right', padx=2)
btn_k_cdst = tk.Button(r_c2, text="K", command=lambda: open_konqueror_at(var_laker_copy_dst.get()), bg="#16A085", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_k_cdst.pack(side='right', padx=(0, 2))
ToolTip(btn_k_cdst, "使用 Konqueror 開啟目的路徑")
btn_t_cdst = tk.Button(r_c2, text="T", command=lambda: open_terminal_at(var_laker_copy_dst.get()), bg="#34495E", fg="#FFFFFF", font=("Helvetica", 8, "bold"), padx=3, pady=0)
btn_t_cdst.pack(side='right', padx=(0, 2))
ToolTip(btn_t_cdst, "開啟終端機並前往目的路徑")
btn_brw_cdst = tk.Button(r_c2, text="...", command=lambda: brw_dir(var_laker_copy_dst))
btn_brw_cdst.pack(side='right', padx=(0, 2))
entry_cdst = tk.Entry(r_c2, textvariable=var_laker_copy_dst)
entry_cdst.pack(side='left', fill='x', expand=True)
attach_tab_completion(entry_cdst, auto_complete_path)
btn_exec_copy = tk.Button(f_laker_copy, text="Copy / Extract File", command=do_laker_file_copy, bg="#7F8C8D", fg="#FFFFFF", font=("Helvetica", 10, "bold"))
btn_exec_copy.pack(fill='x', pady=4, padx=2)
ToolTip(btn_exec_copy, "複製檔案或資料夾，若為壓縮檔則自動解壓")
var_laker_dr.trace('w', lambda *args: debounce("dr_status", 180, check_path_status, var_laker_dr.get(), lbl_dr_status))
var_laker_lib.trace('w', lambda *args: debounce("lib_status", 180, check_path_status, var_laker_lib.get(), lbl_lib_status))
var_laker_tf.trace('w', lambda *args: debounce("tf_status", 180, check_tf_file_status, var_laker_tf.get(), lbl_tf_status))
var_laker_udd.trace('w', lambda *args: debounce("udd_status", 180, check_path_status, var_laker_udd.get(), lbl_udd_status))
var_laker_pdk.trace('w', lambda *args: debounce("pdk_status", 180, check_path_status, var_laker_pdk.get(), lbl_pdk_status))
def on_work_dir_change(*args):
    w_dir = var_laker_work_dir.get().strip()
    check_path_status(w_dir, lbl_work_dir_status)
    update_create_dirs_button_state()
    # Only suggest a LAYOUT PATH when the field is empty (never overwrite user/auto results).
    if w_dir and not var_layout_path.get().strip() and mode_var.get() == "laker":
        gds_dir = os.path.join(w_dir, "gds").replace('\\', '/')
        if os.path.isdir(gds_dir):
            auto_set(var_layout_path, gds_dir, "layout_path")
var_laker_work_dir.trace('w', lambda *args: debounce("work_dir", 180, on_work_dir_change))
var_laker_subdirs.trace('w', lambda *args: update_create_dirs_button_state())
var_laker_copy_src.trace('w', lambda *args: debounce("copy_src", 180, check_path_status, var_laker_copy_src.get(), lbl_copy_src_status))
var_laker_copy_dst.trace('w', lambda *args: debounce("copy_dst", 180, check_path_status, var_laker_copy_dst.get(), lbl_copy_dst_status))
frame_verify_mgmt = tk.Frame(frame_auto)
f_vm_ctrl = tk.Frame(frame_verify_mgmt, pady=3, bg="#2C3E50")
f_vm_ctrl.pack(fill='x', pady=2)

def manual_scan_block_action():
    refresh_verify_mgmt_ui(force=True)

btn_vm_refresh = tk.Button(f_vm_ctrl, text="O", command=manual_scan_block_action, bg="#27AE60", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=8, pady=1)
btn_vm_refresh.pack(side='left', padx=4)
ToolTip(btn_vm_refresh, "重新掃描當前模組之驗證報告與檔案狀態")

show_vm_md5_var = tk.IntVar(value=0)
def toggle_vm_time_md5_display():
    show_vm_md5_var.set(1 - show_vm_md5_var.get())
    if show_vm_md5_var.get() == 1:
        btn_vm_toggle_time.config(text="Mode: MD5", bg="#8E44AD")
    else:
        btn_vm_toggle_time.config(text="Mode: Time", bg="#2980B9")
    recolor_button_icon(btn_vm_toggle_time)
    render_verify_mgmt_cards()

btn_vm_toggle_time = tk.Button(f_vm_ctrl, text="Mode: Time", command=toggle_vm_time_md5_display, bg="#2980B9", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=6, pady=1)
btn_vm_toggle_time.pack(side='left', padx=4)
ToolTip(btn_vm_toggle_time, "切換顯示完成時間或檔案 MD5 碼")

vm_time_correction_var = tk.StringVar(value="+00:00:00")

def update_verify_readme_button_state(blk_info=None):
    if 'btn_vm_readme' not in globals() or not btn_vm_readme:
        return
    p_curr = project_var.get().strip() if 'project_var' in globals() else ""
    b_curr = block_var.get().strip() if 'block_var' in globals() else ""
    blk_dir = (blk_info or {}).get("blk_dir", "") if isinstance(blk_info, dict) else ""
    if not blk_dir and p_curr and b_curr:
        blk_dir = home_path(p_curr, "HARD_MACROS", b_curr)
    gds_dir = os.path.join(blk_dir, "gds") if blk_dir else ""
    writable_parent = gds_dir if os.path.isdir(gds_dir) else blk_dir
    can_write = bool(writable_parent and os.path.isdir(writable_parent) and os.access(writable_parent, os.W_OK))
    if can_write:
        btn_vm_readme.config(state="normal", bg="#16A085", fg="#FFFFFF", disabledforeground="#7F8C8D")
    else:
        btn_vm_readme.config(state="disabled", bg="#BDC3C7", fg="#7F8C8D", disabledforeground="#7F8C8D")

def do_create_readme_curr():
    p_curr = project_var.get().strip() if 'project_var' in globals() else ""
    b_curr = block_var.get().strip() if 'block_var' in globals() else ""
    if p_curr and b_curr:
        blk_info = cache_get_block((p_curr, b_curr))
        if not blk_info:
            blk_info = scan_single_block_detail_data(p_curr, b_curr)
            cache_put_block((p_curr, b_curr), blk_info)
        create_block_readme(blk_info)
    else:
        mb.showwarning("Warning", "Please select Project and Block first!")

btn_vm_readme = tk.Button(f_vm_ctrl, text="README", command=do_create_readme_curr, bg="#16A085", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=6, pady=1)
btn_vm_readme.pack(side='right', padx=4)
ToolTip(btn_vm_readme, "在當前模組之 gds 資料夾生成標準 README 檔案")
update_verify_readme_button_state()

def do_load_curr_block_to_main():
    p_curr = project_var.get().strip() if 'project_var' in globals() else ""
    b_curr = block_var.get().strip() if 'block_var' in globals() else ""
    if p_curr and b_curr:
        blk_info = cache_get_block((p_curr, b_curr))
        if not blk_info:
            blk_info = scan_single_block_detail_data(p_curr, b_curr)
            cache_put_block((p_curr, b_curr), blk_info)
        load_block_to_main(blk_info)
        switch_to_app_mode("auto")
    else:
        mb.showwarning("Warning", "Please select Project and Block first!")

btn_vm_load = tk.Button(f_vm_ctrl, text="Load to Main", command=do_load_curr_block_to_main, bg="#34495E", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=6, pady=1)
btn_vm_load.pack(side='left', padx=4)
ToolTip(btn_vm_load, "將當前模組之 GDS/CDL 參數載入至主編輯器")

def do_open_curr_block_term():
    p_curr = project_var.get().strip() if 'project_var' in globals() else ""
    b_curr = safe_unicode(block_var.get()).strip() if 'block_var' in globals() else ""
    if p_curr and b_curr:
        b_dir = home_path(p_curr, "HARD_MACROS", b_curr)
        open_terminal_at(b_dir)
    else:
        mb.showwarning("Warning", "Please select Project and Block first!")

btn_vm_term = tk.Button(f_vm_ctrl, text="Terminal (Block)", command=do_open_curr_block_term, bg="#34495E", fg="#FFFFFF", font=("Helvetica", 9, "bold"), padx=6, pady=1)
btn_vm_term.pack(side='left', padx=4)
ToolTip(btn_vm_term, "在當前模組之根目錄開啟終端機")

lbl_vm_cell_title = tk.Label(f_vm_ctrl, text="Cell Verification Dashboard", font=("Helvetica", 10, "bold"), bg="#2C3E50", fg="#ECF0F1")
lbl_vm_cell_title.pack(side='left', padx=10)

lbl_vm_overall_badge = tk.Label(f_vm_ctrl, text="--", font=("Helvetica", 9, "bold"), bg="#34495E", fg="#FFFFFF", padx=8, pady=1)
lbl_vm_overall_badge.pack(side='right', padx=4)

lbl_vm_summary_pills = tk.Label(f_vm_ctrl, text="", font=("Helvetica", 9), bg="#2C3E50", fg="#ECF0F1", padx=6)
lbl_vm_summary_pills.pack(side='right', padx=4)
f_vm_canvas_container = tk.Frame(frame_verify_mgmt)
f_vm_canvas_container.pack(fill='both', expand=True, pady=2)
canvas_vm = tk.Canvas(f_vm_canvas_container, bd=0, highlightthickness=0)
scrollbar_vm = tk.Scrollbar(f_vm_canvas_container, orient="vertical", command=canvas_vm.yview)
scrollable_frame_vm = tk.Frame(canvas_vm)
canvas_vm.configure(yscrollcommand=scrollbar_vm.set)
scrollbar_vm.pack(side='right', fill='y')
canvas_vm.pack(side='left', fill='both', expand=True)
canvas_vm_window = canvas_vm.create_window((0, 0), window=scrollable_frame_vm, anchor='nw')
scrollable_frame_vm.bind("<Configure>", lambda e: canvas_vm.configure(scrollregion=canvas_vm.bbox("all")))
canvas_vm.bind("<Configure>", lambda e: canvas_vm.itemconfig(canvas_vm_window, width=e.width))
def _on_vm_mousewheel(event):
    if canvas_vm.winfo_ismapped():
        try:
            x, y = canvas_vm.winfo_pointerxy()
            w_under = canvas_vm.winfo_containing(x, y)
            curr = w_under
            is_child = False
            while curr:
                if curr == canvas_vm or curr == scrollable_frame_vm:
                    is_child = True
                    break
                curr = getattr(curr, 'master', None)
            if not is_child:
                return
        except Exception:
            pass
        if hasattr(event, 'delta') and event.delta:
            step = int(-1 * (float(event.delta) / 120.0))
            if step == 0:
                step = -1 if event.delta > 0 else 1
            canvas_vm.yview_scroll(step, "units")
        elif getattr(event, 'num', None) == 4:
            canvas_vm.yview_scroll(-1, "units")
        elif getattr(event, 'num', None) == 5:
            canvas_vm.yview_scroll(1, "units")
canvas_vm.bind_all("<MouseWheel>", _on_vm_mousewheel)
canvas_vm.bind_all("<Button-4>", _on_vm_mousewheel)
canvas_vm.bind_all("<Button-5>", _on_vm_mousewheel)
frame_exec = tk.Frame(w)
frame_exec.pack(fill='x', pady=2)
btn_exec_orig = tk.Button(frame_exec, text="Execute", command=run_original, bg="#4A7C59", fg="#FFFFFF", activebackground="#4A7C59", activeforeground="#FFFFFF")
btn_exec_orig.pack(side='left', fill='x', expand=True, padx=2)
ToolTip(btn_exec_orig, "執行所選的建立與啟動步驟")
frame_smart_btns = tk.Frame(frame_exec)
frame_top_exec_btns = tk.Frame(frame_smart_btns)
frame_top_exec_btns.pack(fill='x', pady=1)
btn_full = tk.Button(frame_top_exec_btns, text="mkdir & RUN dvgui ALL", command=run_full, bg="#A95468", fg="#FFFFFF", activebackground="#A95468", activeforeground="#FFFFFF")
ToolTip(btn_full, "建立所有驗證資料夾並啟動工具")
btn_dvgui = tk.Button(frame_top_exec_btns, text="RUN dvgui ALL", command=run_dvgui_only, bg="#5C7A95", fg="#FFFFFF", activebackground="#5C7A95", activeforeground="#FFFFFF")
ToolTip(btn_dvgui, "直接啟動現有的驗證工具")
btn_mkdir_only = tk.Button(frame_top_exec_btns, text="mkdir dvgui", command=lambda: execute_core(1, 0, 0), bg="#7D6A9E", fg="#FFFFFF", activebackground="#7D6A9E", activeforeground="#FFFFFF")
ToolTip(btn_mkdir_only, u"建立資料夾並產生 dvgui.cfg，但不執行 dvgui&")
for _col, (_b, _wgt) in enumerate(((btn_full, 2), (btn_mkdir_only, 1), (btn_dvgui, 1))):
    frame_top_exec_btns.grid_columnconfigure(_col, weight=_wgt, uniform="run_row")
    _b.grid(row=0, column=_col, sticky='ew', padx=2)
btn_play_last = tk.Button(frame_top_exec_btns, command=run_last_batch, bg="#D5D8DC", fg="#FFFFFF",
                          activebackground="#27AE60", activeforeground="#FFFFFF", state="disabled")
decorate_button(btn_play_last, "play", True)
btn_play_last.config(width=30, height=18)
btn_play_last.grid(row=0, column=3, sticky='ns', padx=2)
ToolTip(btn_play_last, u"一鍵按下「上一次一鍵開啟」的所有 dvgui 視窗裡的 Run（其他 dvgui 不受影響）")
frame_single_run_btns = tk.Frame(frame_smart_btns)
frame_single_run_btns.pack(fill='x', pady=1)
frame_term = tk.Frame(w)
frame_term.pack(fill='x', pady=2)
btn_clear = tk.Button(frame_term, text="\u2716", command=clear_log, padx=2, pady=0)
btn_clear.pack(side='left', padx=(0, 2))
ToolTip(btn_clear, "清除終端機記錄")
tk.Label(frame_term, text="Terminal:").pack(side='left')
f_quick_select = tk.Frame(frame_term, bg="black")
f_quick_select.pack(side='left', fill='x', expand=True, padx=5)
lbl_default_tab_hint = tk.Label(f_quick_select, text="Hint: Press <Tab> to quickly auto-complete paths and option menus", fg="#7F8C8D", bg="black", font=("Helvetica", 9))
lbl_default_tab_hint.pack(side='left', padx=5)
te = tk.Entry(w, bg='black', fg='white', insertbackground='white')
te.pack(side='bottom', fill='x')
te.bind("<Return>", cmd)
attach_entry_history(te, None, "cmd")
tt = tk.Text(w, height=8, state='disabled', bg='black', fg='white')
tt.pack(fill='both', expand=True)
def set_main_terminal_layout(active_mode):
    # Verify list remains the expanding area; Terminal follows below at fixed height.
    try:
        if active_mode == "verify":
            tt.config(height=5)
            tt.pack_configure(fill='x', expand=False)
        else:
            tt.config(height=8)
            tt.pack_configure(fill='both', expand=True)
    except Exception:
        pass
if _pending_logs:
    try:
        tt.config(state='normal')
        for _p_msg in _pending_logs:
            tt.insert('end', _p_msg + '\n')
        tt.config(state='disabled')
        tt.see('end')
    except Exception:
        pass
    _pending_logs = []
with AutoFill():
    de_var.set(os.getcwd())
set_def_folders()
set_def_cfg()
on_smart_toggle()
check_dir_status()
update_smart_buttons_visibility_and_state()
update_create_dirs_button_state()
de_var.trace('w', update_clean_button_visibility)
de_var.trace('w', lambda *args: debounce("block_health", 250, trigger_block_health_refresh))
dir_mode_var.trace('w', lambda *args: debounce("block_health", 150, trigger_block_health_refresh))
mode_var.trace('w', update_clean_button_visibility)
update_clean_button_visibility()
update_top_nav_tab_styles(mode_var.get())
trigger_block_health_refresh()


# ---------------------------------------------------------------------------
# Startup: icons, session restore, UI queue pump
# ---------------------------------------------------------------------------
for _btn, _ic in ((btn_nav_auto, "gear"), (btn_nav_text, "text"), (btn_nav_laker, "chip"), (btn_nav_verify, "shield")):
    decorate_button(_btn, _ic, False)
btn_clear.config(text="Clear")
decorate_button(btn_help, None, False)
try:
    btn_help.config(text="", bitmap="question", width=20)
except Exception:
    pass
decorate_button(btn_bh_refresh, "refresh", False)
decorate_button(btn_vm_refresh, "refresh", True)


def restore_session_state():
    """Restore project/block/folders and still-valid file paths from the last run."""
    sess = load_input_history().get("_session")
    if not isinstance(sess, dict):
        return False
    restored = False
    try:
        if sess.get("dir_mode") == "orig" and dir_mode_var.get() != "orig":
            toggle_dir_mode()
        if sess.get("folders"):
            fe.delete(0, 'end')
            fe.insert(0, sess["folders"])
        if sess.get("dir_mode") == "orig":
            d = sess.get("dir", "")
            if d and os.path.isdir(d):
                de_var.set(d)
                restored = True
        else:
            p = sess.get("project", "")
            if p and os.path.isdir(home_path(p)):
                project_var.set(p)
                b = sess.get("block", "")
                if b and os.path.isdir(home_path(p, "HARD_MACROS", b)):
                    block_var.set(b)
                restored = True
        with AutoFill():
            for key, var in (("layout_path", var_layout_path), ("src_path", var_src_path),
                             ("pwr_tcl", var_pwr_tcl), ("pwr_tcl_drc", var_pwr_tcl_drc)):
                val = sess.get(key, "")
                if val and os.path.exists(resolve_path(val)):
                    var.set(val)
            for key, var in (("layout_pri", var_layout_pri), ("src_pri", var_src_pri)):
                if sess.get(key):
                    var.set(sess[key])
        for key, var, om in (("foundry", var_f, om_f), ("process", var_p, om_p),
                             ("proctype", var_t, om_t), ("condition", var_c, om_c)):
            if sess.get(key):
                var.set(sess[key])
        update_dynamic_folder_ui()
    except Exception as e:
        log("> Restore session error: " + safe_unicode(e))
    if restored:
        log("> Restored last session: %s / %s" % (sess.get("project", "-"), sess.get("block", "-")))
    return restored

def _on_toplevel_map(event):
    try:
        top = event.widget
        if getattr(top, "_iconized", False):
            return
        top._iconized = True
        top.after(30, lambda: (auto_iconize(top), install_path_tail_view(top)))
    except Exception:
        pass

w.bind_class("Toplevel", "<Map>", _on_toplevel_map, add="+")

def on_main_window_close():
    stop_block_health_monitor()
    cancel_all_debounces()
    save_all_current_inputs_to_history()
    save_session_state()
    try:
        w.destroy()
    except Exception:
        pass

w.protocol("WM_DELETE_WINDOW", on_main_window_close)
_started_in_cfg_folder = False
try:
    _started_in_cfg_folder = os.path.isfile(os.path.join(os.getcwd(), "dvgui_run.cfg")) or os.path.isfile(os.path.join(os.getcwd(), "dvgui.cfg"))
except Exception:
    pass
if not os.environ.get("DVGUI_NO_RESTORE") and not _started_in_cfg_folder:
    restore_session_state()
if _started_in_cfg_folder:
    w.after(600, load_cfg_from_cwd)
auto_iconize(w)
install_path_tail_view(w)
update_top_nav_tab_styles(mode_var.get())
w.after(80, _drain_queues)
w.after(400, lambda: (on_rule_change() if dir_mode_var.get() == "rule" else check_dir_status()))

if __name__ == '__main__':
    w.mainloop()
