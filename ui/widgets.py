"""Wiederverwendbare Oberflächenbausteine im bestehenden Bytebeat-Flux-Design."""
from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ui.theme import (BLUE, BLUE_HOVER, BORDER, CYAN, DANGER, DANGER_HOVER, GREEN, MUTED, NAV_HOVER,
                      PANEL, PANEL_ALT, PANEL_HOVER, SELECTED_CARD, TEXT)


class Label(ctk.CTkLabel):
    """CTkLabel, dessen Umbruchbreite sich bei kleinen Fenstern automatisch verkleinert."""

    def __init__(self, master, *args, wraplength: int = 0, **kwargs):
        if wraplength:
            kwargs["wraplength"] = wraplength
        super().__init__(master, *args, **kwargs)
        self._base_wrap = int(wraplength or 0)
        self._current_wrap = self._base_wrap

    def fit_wrap(self, available: int) -> None:
        if not self._base_wrap:
            return
        target = max(240, min(self._base_wrap, int(available)))
        if target != self._current_wrap:
            self._current_wrap = target
            try:
                self.configure(wraplength=target)
            except Exception:
                pass


def iter_widgets(root):
    """Alle Nachfahren eines Widgets (tiefensuche)."""
    stack = list(root.winfo_children())
    while stack:
        widget = stack.pop()
        yield widget
        try:
            stack.extend(widget.winfo_children())
        except Exception:
            continue


_BUTTON_STYLES = {
    "primary": dict(fg_color=BLUE, hover_color=BLUE_HOVER, text_color=TEXT),
    "secondary": dict(fg_color=PANEL_ALT, hover_color=PANEL_HOVER, text_color=TEXT),
    "danger": dict(fg_color=DANGER, hover_color=DANGER_HOVER, text_color=TEXT),
    "ghost": dict(fg_color="transparent", hover_color=NAV_HOVER, text_color=MUTED),
}


def button(parent, text: str, command: Callable | None = None, *, kind: str = "secondary",
           width: int = 0, height: int = 40, size: int = 14, **kwargs):
    """Einheitlicher Button (Höhe, Radius, Schrift) in vier Varianten."""
    style = dict(_BUTTON_STYLES[kind])
    style.update(kwargs)
    options = dict(text=text, height=height, corner_radius=10,
                   font=ctk.CTkFont(size=size, weight="bold"), command=command)
    options.update(style)          # Stil und Aufrufer-Überschreibungen (z. B. corner_radius, state)
    if width:
        options["width"] = width
    return ctk.CTkButton(parent, **options)


def chip(parent, text: str, *, color: str = MUTED, fill: str = PANEL_ALT, size: int = 11) -> Label:
    """Kleine abgerundete Statusmarke."""
    return Label(parent, text=f" {text} ", text_color=color, fg_color=fill, corner_radius=8,
                 font=ctk.CTkFont(size=size, weight="bold"))


def stat_tile(parent, caption: str, value: str, *, accent: str = CYAN):
    """Kennzahl-Kachel; gibt (Frame, Wert-Label) zurück, damit der Wert aktualisiert werden kann."""
    frame = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=12, border_width=1, border_color=BORDER)
    Label(frame, text=caption.upper(), text_color=MUTED, anchor="w",
          font=ctk.CTkFont(size=11, weight="bold")).pack(fill="x", padx=14, pady=(10, 0))
    value_label = Label(frame, text=value, text_color=accent, anchor="w",
                        font=ctk.CTkFont(size=20, weight="bold"))
    value_label.pack(fill="x", padx=14, pady=(0, 10))
    return frame, value_label


def step_card(parent, number: int | None, title: str, description: str | None = None):
    """Karte mit nummeriertem Kopf (Schritt 1-3) oder reiner Titelzeile."""
    frame = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=14, border_width=1, border_color=BORDER)
    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", padx=18, pady=(16, 2))
    if number is not None:
        Label(header, text=str(number), width=28, height=28, corner_radius=14, fg_color=BLUE,
              text_color=TEXT, font=ctk.CTkFont(size=14, weight="bold")).pack(side="left", padx=(0, 10))
    Label(header, text=title, text_color=TEXT, anchor="w",
          font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
    if description:
        Label(frame, text=description, text_color=MUTED, wraplength=920, justify="left", anchor="w",
              font=ctk.CTkFont(size=13)).pack(anchor="w", padx=18, pady=(2, 10))
    return frame


class TaskCard(ctk.CTkFrame):
    """Anklickbare Karte für einen Verarbeitungsschritt (an/aus) mit Beschreibung."""

    def __init__(self, master, *, icon: str, title: str, description: str, variable,
                 on_toggle: Callable[[], None] | None = None):
        super().__init__(master, fg_color=PANEL_ALT, corner_radius=12, border_width=2, border_color=BORDER)
        self.variable = variable
        self.on_toggle = on_toggle
        self.grid_columnconfigure(1, weight=1)
        self.icon_label = Label(self, text=icon, width=36, text_color=CYAN,
                                font=ctk.CTkFont(size=24, weight="bold"))
        self.icon_label.grid(row=0, column=0, rowspan=2, padx=(10, 4), pady=10, sticky="n")
        self.title_label = Label(self, text=title, anchor="w", text_color=TEXT,
                                 font=ctk.CTkFont(size=14, weight="bold"))
        self.title_label.grid(row=0, column=1, sticky="ew", padx=(4, 6), pady=(10, 0))
        self.description_label = Label(self, text=description, anchor="w", justify="left", wraplength=210,
                                       text_color=MUTED, font=ctk.CTkFont(size=12))
        self.description_label.grid(row=1, column=1, sticky="ew", padx=(4, 6), pady=(0, 10))
        self.state_chip = chip(self, "AUS")
        self.state_chip.grid(row=0, column=2, padx=(0, 10), pady=(10, 0), sticky="ne")
        for widget in (self, self.icon_label, self.title_label, self.description_label, self.state_chip):
            widget.bind("<Button-1>", self._on_click)
        self.refresh()

    def _on_click(self, _event=None):
        self.variable.set(not bool(self.variable.get()))
        self.refresh()
        if self.on_toggle is not None:
            self.on_toggle()

    def refresh(self) -> None:
        selected = bool(self.variable.get())
        self.configure(border_color=CYAN if selected else BORDER,
                       fg_color=SELECTED_CARD if selected else PANEL_ALT)
        self.state_chip.configure(text=" AN " if selected else " AUS ",
                                  text_color=GREEN if selected else MUTED)
