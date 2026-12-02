"""Strikter, display-loser Ersatz für tkinter und customtkinter.

Zweck: Die MusicRipper-Oberfläche lässt sich damit in CI und in Umgebungen ohne
Tk (Linux-Container, Windows-Runner ohne Display) aufbauen, durchklicken und mit
Ereignissen füttern. Der Stub ist absichtlich *streng*: Aufrufe von Methoden,
die es im echten Toolkit nicht gibt (z. B. ``StringVar.configure``), lösen eine
``AttributeError`` aus – genau die Fehlerklasse, die statische Prüfer nicht sehen.

Verwendung::

    from tests.fake_tk import install
    handle = install()          # setzt sys.modules["tkinter"/"customtkinter"]
    import ui.app as app_module
    ...
    handle.uninstall()
"""
from __future__ import annotations

import itertools
import sys
import types
from typing import Any, Callable

_ids = itertools.count(1)


class FakeTclError(Exception):
    pass


class FakeVar:
    """tkinter.Variable – bewusst OHNE configure()/values (wie im Original)."""

    def __init__(self, master=None, value=None, name=None, **_kw):
        self._value = value
        self._traces: list[Callable] = []

    def get(self):
        return self._value

    def set(self, value):
        self._value = value
        for callback in list(self._traces):
            try:
                callback("", "", "write")
            except TypeError:
                callback()

    def trace_add(self, mode, callback):
        self._traces.append(callback)
        return f"trace{len(self._traces)}"

    def trace_remove(self, mode, cbname):
        pass


class FakeStringVar(FakeVar):
    def __init__(self, master=None, value="", name=None, **kw):
        super().__init__(master, str(value), name)


class FakeBooleanVar(FakeVar):
    def __init__(self, master=None, value=False, name=None, **kw):
        super().__init__(master, bool(value), name)


class FakeIntVar(FakeVar):
    def __init__(self, master=None, value=0, name=None, **kw):
        super().__init__(master, int(value), name)


class FakeDoubleVar(FakeVar):
    def __init__(self, master=None, value=0.0, name=None, **kw):
        super().__init__(master, float(value), name)


class FakeFont:
    def __init__(self, *args, **kw):
        self.opts = dict(kw)

    def configure(self, **kw):
        self.opts.update(kw)

    def cget(self, key):
        return self.opts.get(key)


class FakeImage:
    def __init__(self, *args, **kw):
        self.opts = dict(kw)

    def configure(self, **kw):
        self.opts.update(kw)


class FakeWidget:
    """Gemeinsame Basis für alle Widgets, Toplevels und das Hauptfenster."""

    registry: list["FakeWidget"] = []

    def __init__(self, master=None, *args, **kw):
        self.master = master
        self._opts: dict[str, Any] = dict(kw)
        self._children: list[FakeWidget] = []
        self._alive = True
        self._after: dict[str, tuple] = {}
        self._bindings: dict[str, list] = {}
        self._protocols: dict[str, Any] = {}
        self._geometry = kw.get("geometry", "")
        self._grid_info: dict[str, Any] | None = None
        self._pack_info: dict[str, Any] | None = None
        self._text = ""
        self._value = 0.0
        self._mode = kw.get("mode", "determinate")
        self._running = False
        self._state = kw.get("state", "normal")
        self._selected = False
        self._clipboard = ""
        self._titles = ""
        self.tk = types.SimpleNamespace(splitlist=lambda data: tuple(str(data).split()))
        if master is not None and hasattr(master, "_children"):
            master._children.append(self)
        FakeWidget.registry.append(self)
        var = kw.get("variable")
        if isinstance(var, FakeVar):
            self._variable = var
        else:
            self._variable = None
        if "text" in kw:
            self._text = kw["text"]
        # command-Callback-Tracking für Tests
        self.command = kw.get("command")

    # -- Optionen ---------------------------------------------------------
    def configure(self, require_redraw=False, **kw):
        if not self._alive:
            raise FakeTclError("bad window path name (destroyed widget)")
        self._opts.update(kw)
        if "text" in kw:
            self._text = kw["text"]
        if "state" in kw:
            self._state = kw["state"]
        if "command" in kw:
            self.command = kw["command"]
        if "mode" in kw:
            self._mode = kw["mode"]
        if "variable" in kw and isinstance(kw["variable"], FakeVar):
            self._variable = kw["variable"]
        return None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        return self._opts.get(key)

    # -- Geometrie-Manager ------------------------------------------------
    def grid(self, **kw):
        self._grid_info = dict(kw)

    def pack(self, **kw):
        self._pack_info = dict(kw)

    def place(self, **kw):
        self._grid_info = dict(kw)

    def grid_forget(self):
        self._grid_info = None

    grid_remove = grid_forget

    def pack_forget(self):
        self._pack_info = None

    def grid_configure(self, **kw):
        self._grid_info = dict(kw)

    def grid_info(self):
        return dict(self._grid_info or {})

    def grid_propagate(self, flag=None):
        return True

    def pack_propagate(self, flag=None):
        return True

    def grid_columnconfigure(self, index, **kw):
        pass

    def grid_rowconfigure(self, index, **kw):
        pass

    columnconfigure = grid_columnconfigure
    rowconfigure = grid_rowconfigure

    # -- Lebenszyklus -----------------------------------------------------
    def destroy(self):
        for child in list(self._children):
            child.destroy()
        self._alive = False
        if self.master is not None and hasattr(self.master, "_children"):
            if self in self.master._children:
                self.master._children.remove(self)

    def winfo_exists(self):
        return 1 if self._alive else 0

    def winfo_children(self):
        return list(self._children)

    def winfo_width(self):
        return 900

    def winfo_height(self):
        return 700

    def winfo_reqwidth(self):
        return 300

    def winfo_reqheight(self):
        return 40

    def winfo_toplevel(self):
        node = self
        while node.master is not None:
            node = node.master
        return node

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def winfo_rootx(self):
        return 0

    def winfo_rooty(self):
        return 0

    def winfo_ismapped(self):
        return 1

    def winfo_manager(self):
        if self._grid_info is not None:
            return "grid"
        if self._pack_info is not None:
            return "pack"
        return ""

    def winfo_viewable(self):
        return 1

    # -- Ereignisse / Zeitgeber -------------------------------------------
    def bind(self, sequence=None, func=None, add=None):
        self._bindings.setdefault(sequence, []).append(func)
        return f"bind{next(_ids)}"

    def unbind(self, sequence, funcid=None):
        self._bindings.pop(sequence, None)

    def bind_all(self, sequence=None, func=None, add=None):
        return self.bind(sequence, func, add)

    def after(self, ms, func=None, *args):
        ident = f"after#{next(_ids)}"
        self._after[ident] = (ms, func, args)
        return ident

    def after_idle(self, func, *args):
        return self.after(0, func, *args)

    def after_cancel(self, ident):
        self._after.pop(ident, None)

    def run_afters(self, *, only_ms_below: int | None = None):
        """Testhilfe: geplante after-Callbacks einmal ausführen."""
        pending = list(self._after.items())
        for ident, (ms, func, args) in pending:
            if only_ms_below is not None and ms >= only_ms_below:
                continue
            self._after.pop(ident, None)
            if func is not None:
                func(*args)

    def update(self):
        pass

    def update_idletasks(self):
        pass

    def mainloop(self, n=0):
        pass

    def quit(self):
        pass

    # -- Fensterfunktionen ------------------------------------------------
    def title(self, text=None):
        if text is not None:
            self._titles = text
        return self._titles

    def geometry(self, spec=None):
        if spec is not None:
            self._geometry = spec
        return self._geometry

    def minsize(self, width=None, height=None):
        pass

    def maxsize(self, width=None, height=None):
        pass

    def resizable(self, width=None, height=None):
        pass

    def attributes(self, *args):
        return None

    def iconbitmap(self, *args, **kw):
        pass

    def iconphoto(self, *args, **kw):
        pass

    def protocol(self, name=None, func=None):
        if func is not None:
            self._protocols[name] = func
        return self._protocols.get(name)

    def transient(self, master=None):
        pass

    def withdraw(self):
        self._state = "withdrawn"

    def deiconify(self):
        self._state = "normal"

    def iconify(self):
        self._state = "iconic"

    def state(self, new=None):
        if new is not None:
            self._state = new
        return self._state

    def lift(self, *args):
        pass

    def lower(self, *args):
        pass

    def focus(self):
        pass

    def focus_set(self):
        pass

    def focus_force(self):
        pass

    def grab_set(self):
        pass

    def grab_release(self):
        pass

    def wait_window(self, window=None):
        pass

    def clipboard_get(self):
        return self._clipboard

    def clipboard_clear(self):
        self._clipboard = ""

    def clipboard_append(self, text):
        self._clipboard += text

    def event_generate(self, *args, **kw):
        pass

    def option_add(self, *args, **kw):
        pass

    # -- Spezifische Widget-Methoden (Union der CTk-Widgets) --------------
    # Label / Button
    def invoke(self):
        if self.command is not None and self._state != "disabled":
            return self.command()

    # Fortschrittsbalken
    def set(self, value, *args, **kw):
        if self._variable is not None and not isinstance(value, float):
            self._variable.set(value)
        self._value = value

    def get(self, *args, **kw):
        if self._variable is not None:
            return self._variable.get()
        if type(self).__name__ in {"CTkTextbox", "CTkEntry"}:
            return self._text if isinstance(self._text, str) else ""
        return self._value

    def start(self):
        self._running = True

    def stop(self):
        self._running = False

    def step(self):
        pass

    # Checkbox / Switch / RadioButton
    def select(self, *args):
        self._selected = True
        if self._variable is not None:
            self._variable.set(True)

    def deselect(self):
        self._selected = False
        if self._variable is not None:
            self._variable.set(False)

    def toggle(self):
        self._selected = not self._selected

    # Textbox / Entry
    def insert(self, index, text, *args):
        self._text = (self._text or "") + str(text)
        self._is_textbox = True

    def delete(self, first, last=None):
        self._text = ""

    def see(self, index):
        pass

    def tag_config(self, *args, **kw):
        pass

    def tag_configure(self, *args, **kw):
        pass

    def tag_add(self, *args, **kw):
        pass

    def tag_remove(self, *args, **kw):
        pass

    def tag_bind(self, *args, **kw):
        pass

    # ScrollableFrame
    @property
    def _parent_canvas(self):
        return FakeWidget(self)

    @property
    def _scrollbar(self):
        return FakeWidget(self)

    # Tabview / Segmented / OptionMenu
    def add(self, name):
        return FakeWidget(self)

    def tab(self, name):
        return FakeWidget(self)

    def yview_moveto(self, fraction):
        pass

    def yview(self, *args):
        pass

    def xview(self, *args):
        pass

    def scroll(self, *args, **kw):
        pass

    def index(self, *args, **kw):
        return 0

    def focus_get(self):
        return None


class FakeToplevel(FakeWidget):
    pass


class FakeRoot(FakeWidget):
    def __init__(self, *args, **kw):
        super().__init__(None, **kw)


def _widget_class(name: str):
    return type(name, (FakeWidget,), {})


_scaling_calls: list[tuple[str, Any]] = []


def _build_customtkinter() -> types.ModuleType:
    module = types.ModuleType("customtkinter")
    module.__dict__["__fake__"] = True
    module.CTk = type("CTk", (FakeRoot,), {})
    module.CTkToplevel = type("CTkToplevel", (FakeToplevel,), {})
    for name in (
        "CTkFrame", "CTkScrollableFrame", "CTkLabel", "CTkButton", "CTkCheckBox",
        "CTkSwitch", "CTkRadioButton", "CTkOptionMenu", "CTkComboBox", "CTkEntry",
        "CTkTextbox", "CTkProgressBar", "CTkSlider", "CTkSegmentedButton",
        "CTkTabview", "CTkScrollbar",
    ):
        setattr(module, name, _widget_class(name))
    module.CTkFont = FakeFont
    module.CTkImage = FakeImage
    module.StringVar = FakeStringVar
    module.BooleanVar = FakeBooleanVar
    module.IntVar = FakeIntVar
    module.DoubleVar = FakeDoubleVar
    module.set_appearance_mode = lambda mode: _scaling_calls.append(("appearance", mode))
    module.set_default_color_theme = lambda theme: _scaling_calls.append(("theme", theme))
    module.set_widget_scaling = lambda factor: _scaling_calls.append(("widget_scaling", factor))
    module.set_window_scaling = lambda factor: _scaling_calls.append(("window_scaling", factor))
    return module


class DialogRecorder:
    """Zeichnet messagebox-/filedialog-Aufrufe auf und liefert steuerbare Antworten."""

    def __init__(self):
        self.calls: list[tuple[str, tuple, dict]] = []
        self.answers: dict[str, Any] = {}

    def make(self, name: str, default):
        def handler(*args, **kw):
            self.calls.append((name, args, kw))
            value = self.answers.get(name, default)
            if callable(value):
                return value(*args, **kw)
            return value
        return handler

    def titles(self, name: str) -> list[str]:
        return [str(call[1][0]) if call[1] else "" for call in self.calls if call[0] == name]


class Handle:
    def __init__(self, saved: dict[str, Any], dialogs: DialogRecorder):
        self._saved = saved
        self.dialogs = dialogs
        self.customtkinter = sys.modules["customtkinter"]
        self.tkinter = sys.modules["tkinter"]

    def uninstall(self):
        for name, original in self._saved.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
        FakeWidget.registry.clear()


def install() -> Handle:
    """Registriert den Fake unter 'tkinter' und 'customtkinter'."""
    names = ("tkinter", "tkinter.filedialog", "tkinter.messagebox",
             "tkinter.simpledialog", "customtkinter", "tkinterdnd2")
    saved = {name: sys.modules.get(name) for name in names}
    dialogs = DialogRecorder()

    tk_module = types.ModuleType("tkinter")
    tk_module.TclError = FakeTclError
    tk_module.StringVar = FakeStringVar
    tk_module.BooleanVar = FakeBooleanVar
    tk_module.IntVar = FakeIntVar
    tk_module.DoubleVar = FakeDoubleVar

    filedialog = types.ModuleType("tkinter.filedialog")
    filedialog.askopenfilename = dialogs.make("askopenfilename", "")
    filedialog.askopenfilenames = dialogs.make("askopenfilenames", ())
    filedialog.askdirectory = dialogs.make("askdirectory", "")
    filedialog.asksaveasfilename = dialogs.make("asksaveasfilename", "")

    messagebox = types.ModuleType("tkinter.messagebox")
    for name in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, name, dialogs.make(name, "ok"))
    for name in ("askyesno", "askokcancel", "askretrycancel"):
        setattr(messagebox, name, dialogs.make(name, True))
    messagebox.askquestion = dialogs.make("askquestion", "yes")
    messagebox.askyesnocancel = dialogs.make("askyesnocancel", True)

    simpledialog = types.ModuleType("tkinter.simpledialog")
    simpledialog.askstring = dialogs.make("askstring", None)

    tk_module.filedialog = filedialog
    tk_module.messagebox = messagebox
    tk_module.simpledialog = simpledialog

    sys.modules["tkinter"] = tk_module
    sys.modules["tkinter.filedialog"] = filedialog
    sys.modules["tkinter.messagebox"] = messagebox
    sys.modules["tkinter.simpledialog"] = simpledialog
    sys.modules["customtkinter"] = _build_customtkinter()
    sys.modules.pop("tkinterdnd2", None)  # Drag & Drop im Test deaktiviert
    return Handle(saved, dialogs)
