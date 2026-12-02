from __future__ import annotations

import json
import importlib.util
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    class _DnDMixin(TkinterDnD.DnDWrapper):
        pass
    DND_AVAILABLE = True
except Exception:
    DND_FILES = None
    _DnDMixin = object
    DND_AVAILABLE = False

from core.app_log import export_diagnostics, log_dir, log_exception, setup_logging
from core.media_types import SUPPORTED_EXTENSIONS, format_duration
from core.job_store import JobStore
from core.model_manager import get_model_catalog, required_model_ids, missing_models
from core.pipeline_planner import build_pipeline_plan
from core.resource_monitor import snapshot as resource_snapshot
from core.version import APP_VERSION
from core.worker_manager import WorkerManager
from ui.theme import (BG, BLUE, BLUE_HOVER, BORDER, CYAN, DANGER_SOFT, DANGER_SOFT_HOVER, GREEN,
                      INSET, MUTED, NAV_ACTIVE, NAV_HOVER, ORANGE, PANEL, PANEL_ALT, PANEL_HOVER, SELECTED_CARD, SIDEBAR, TEXT)
from ui.widgets import Label, TaskCard, button, chip, iter_widgets, stat_tile, step_card


APP_NAME = "MusicRipper"
BASE_DIR = Path(__file__).resolve().parent.parent
BRANDING_DIR = BASE_DIR / "assets" / "branding"
LOGO_PATH = BRANDING_DIR / "bytebeat_flux_logo.png"
if not LOGO_PATH.exists():
    candidates = list(BRANDING_DIR.glob("*.png"))
    if candidates:
        LOGO_PATH = candidates[0]

SUPPORTED = set(SUPPORTED_EXTENSIONS)
MAX_QUEUE_FILES = 50
SCORE_MODEL_OPTIONS = {
    "MuScriptor Medium (Qualität, CPU)": "muscriptor_medium",
    "MuScriptor Small (CPU, sparsamer)": "muscriptor_small",
    "Basic Pitch (ONNX-Modell separat herunterladen)": "basic_pitch",
}
TASK_DEFS = [
    ("stems", "◈", "Stem-Trennung", "Gesang, Drums, Bass & mehr als einzelne Spuren"),
    ("midi", "♫", "MIDI-Erstellung", "Noten aus den Spuren erkennen"),
    ("score", "♬", "Partitur / Noten", "MusicXML, ABC-Notation und Notenliste"),
    ("analysis", "⌁", "Musikanalyse", "Tempo, Taktart, Tonart und Akkorde"),
    ("mastering", "✧", "Mastering", "Klang und Lautheit verbessern"),
    ("transcription", "▤", "Transkription", "Liedtext als TXT, SRT und LRC"),
]
PRESETS = {
    "Karaoke / Instrumental": ({"stems"}, "vocals_instrumental"),
    "Alle Stems": ({"stems"}, "all_stems"),
    "Noten & Akkorde": ({"stems", "midi", "analysis", "score"}, None),
    "Liedtext": ({"transcription"}, None),
    "Nur mastern": ({"mastering"}, None),
    "Komplettpaket": ({"stems", "midi", "analysis", "score", "mastering", "transcription"}, "all_stems"),
}
NAV_GROUPS = [
    ("WORKFLOW", [("dashboard", "⌂", "Dashboard")]),
    ("WERKZEUGE", [("stems", "◈", "Stem-Trennung"), ("midi", "♫", "MIDI-Erstellung"),
                   ("score", "♬", "Partitur / Notenschrift"), ("mastering", "✧", "Mastering"),
                   ("analysis", "⌁", "Musikanalyse"), ("transcription", "▤", "Transkription")]),
    ("SYSTEM", [("hardware", "▦", "Hardware"), ("models", "▣", "KI-Modellverwaltung"),
                ("settings", "⚙", "Einstellungen")]),
]
STEM_FORMAT_LABELS = {
    "WAV · 24 Bit (verlustfrei, groß)": "wav",
    "FLAC · verlustfrei (ca. 50 % kleiner)": "flac",
    "MP3 · 320 kbit/s (klein, verlustbehaftet)": "mp3",
}
HF_TOKEN_URL = "https://huggingface.co/settings/tokens"

def _partitur_model_url(model_size: str) -> str:
    from core.partitur_setup import model_page_url
    return model_page_url(model_size)

MASTERING_OPTIONS = {
    "Auto-Master (transparent & Analyse)": "auto",
    "Transparent / Referenz bewahren": "neutral",
    "Mehr Bass": "bass",
    "Mehr Klarheit": "clarity",
    "Glättung": "smooth",
    "Wärmerer Klang": "warm",
    "Streaming / Lautheit": "streaming",
    "Stereo-Breite": "wide",
    "Stimme nach vorn": "vocal",
    "Mehr Punch": "punch",
    "Referenz-Klang angleichen": "reference",
}


def _settings_file() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home()))
    return base / APP_NAME / "settings.json"


def _read_settings() -> dict:
    try:
        return json.loads(_settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}


def _write_settings(data: dict) -> None:
    path = _settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    # atomar schreiben: ein Absturz mitten im Schreiben darf settings.json nicht beschädigen
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


class MusicRipperApp(ctk.CTk, _DnDMixin):
    def __init__(self):
        super().__init__()
        setup_logging()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        ctk.set_widget_scaling(1.06)
        self.title(f"MusicRipper {APP_VERSION} | Bytebeat Flux")
        self.geometry("1440x920")
        self.minsize(1120, 780)
        self.configure(fg_color=BG)

        settings = _read_settings()
        from core.model_paths import user_models_root, validate_model_root
        configured_model_folder = os.environ.get("MUSICRIPPER_MODELS_DIR", "").strip() or str(settings.get("model_folder", "")).strip()
        if configured_model_folder:
            try:
                self.model_root = validate_model_root(configured_model_folder)
            except Exception as exc:
                messagebox.showwarning(
                    "KI-Modellordner nicht verfügbar",
                    "Der bisher eingestellte Modellordner ist nicht erreichbar oder nicht beschreibbar. "
                    "Bitte wähle einen neuen Speicherort.\n\n" + str(exc), parent=self,
                )
                configured_model_folder = ""
        if not configured_model_folder:
            messagebox.showinfo(
                "MusicRipper – Modellablage einrichten",
                "Bitte wähle zuerst einen Speicherort für die KI-Modelle.\n\n"
                "Dort speichert MusicRipper später Demucs-, Transkriptions-, Partitur- und Mastering-Modelle. "
                "Der Speicherort kann jederzeit in den Einstellungen geändert werden.\n\n"
                "Nimm möglichst ein Laufwerk mit ausreichend freiem Speicherplatz.", parent=self,
            )
            selected_folder = filedialog.askdirectory(
                parent=self, title="Speicherort für MusicRipper-KI-Modelle auswählen",
                initialdir=str(Path.home()), mustexist=False,
            )
            if not selected_folder:
                messagebox.showwarning(
                    "Modellablage erforderlich",
                    "MusicRipper benötigt einen Modell-Speicherort. Das Programm wird beendet, "
                    "damit du beim nächsten Start einen Ordner auswählen kannst.", parent=self,
                )
                self.destroy()
                raise SystemExit(0)
            try:
                self.model_root = validate_model_root(selected_folder)
            except Exception as exc:
                messagebox.showerror("Modellablage nicht verwendbar", str(exc), parent=self)
                self.destroy()
                raise SystemExit(1)
            settings["model_folder"] = str(self.model_root)
            _write_settings(settings)
        else:
            self.model_root = Path(configured_model_folder).expanduser().resolve()
            settings["model_folder"] = str(self.model_root)
            _write_settings(settings)
        self._apply_model_root_environment(self.model_root)
        self._model_root_labels = []
        self._model_scan_buttons = []
        self.model_inventory_scan_active = False
        self.model_inventory_last_scan = 0.0
        self._page_frames = {}
        self._active_page_frame = None
        self.needs_output_folder_selection = not bool(settings.get("output_folder"))
        self.output_root = Path(settings.get("output_folder", str(Path.home() / "MusicRipper_Output")))
        self.output_root = self.output_root.expanduser()
        self.queue_files: list[Path] = []
        self.queue_rows: dict[str, tuple[ctk.CTkLabel, ctk.CTkLabel]] = {}
        self.task_selection = {
            "stems": True, "midi": True, "analysis": True,
            "score": False, "mastering": False, "transcription": False,
        }
        # Quality first: FT is the strongest published 4-stem Demucs variant.
        self.stem_model_name = settings.get("stem_model", "htdemucs_ft")
        self.stem_engine = settings.get("stem_engine", "torch")
        self.stem_output_mode = settings.get("stem_output_mode", "all_stems")
        if self.stem_output_mode not in {"instrumental", "vocals", "vocals_instrumental", "all_stems", "custom"}:
            self.stem_output_mode = "all_stems"
        self.stem_custom_outputs = list(settings.get("stem_custom_outputs", ["vocals", "drums", "bass", "other"]))
        torch_ok = (importlib.util.find_spec("torch") is not None
                    and importlib.util.find_spec("demucs") is not None)
        if self.stem_engine not in {"auto", "onnx", "torch"} or self.stem_engine == "auto":
            self.stem_engine = "torch" if torch_ok else "onnx"
        if self.stem_engine == "torch" and not torch_ok:
            # z. B. im EXE-Build ohne PyTorch: sofort die ONNX-Engine vorwählen, statt unbenutzbare Modelle anzufordern
            self.stem_engine = "onnx"
        # Standard: Qwen3-ASR, sobald das Paket installiert ist, sonst Whisper. Eine vom
        # Benutzer gespeicherte Auswahl bleibt erhalten (früher wurde Whisper bei jedem
        # Start auf Qwen zurückgesetzt).
        default_engine = "qwen3-asr" if importlib.util.find_spec("qwen_asr") is not None else "whisper"
        self.transcription_engine = settings.get("transcription_engine", default_engine)
        self.transcription_language = settings.get("transcription_language", "de")
        self.transcription_use_vocals = bool(settings.get("transcription_use_vocals", True))
        self.transcription_auto_vocals = bool(settings.get("transcription_auto_vocals", False))
        if self.transcription_engine not in {"whisper", "qwen3-asr"}:
            self.transcription_engine = default_engine
        self.whisper_model_name = settings.get(
            "whisper_model", "qwen3-asr-1.7b" if self.transcription_engine == "qwen3-asr" else "large-v3-turbo")
        if self.transcription_engine == "qwen3-asr" and self.whisper_model_name not in {"qwen3-asr-0.6b", "qwen3-asr-1.7b"}:
            self.whisper_model_name = "qwen3-asr-1.7b"
        if self.transcription_engine == "whisper" and self.whisper_model_name not in {"large-v3-turbo", "large-v3", "medium"}:
            self.whisper_model_name = "large-v3-turbo"
        self.score_model = settings.get("score_model", "muscriptor_medium")
        self.mastering_mode = settings.get("mastering_mode", "auto")
        self.mastering_intensity = float(settings.get("mastering_intensity", 0.3))
        self.mastering_target_lufs = float(settings.get("mastering_target_lufs", -14.0))
        self.mastering_true_peak_db = float(settings.get("mastering_true_peak_db", -1.5))
        self.mastering_dynamics_mode = settings.get("mastering_dynamics_mode", "preserve")
        self.mastering_bass_db = float(settings.get("mastering_bass_db", 0.0))
        self.mastering_low_mid_db = float(settings.get("mastering_low_mid_db", 0.0))
        self.mastering_presence_db = float(settings.get("mastering_presence_db", 0.0))
        self.mastering_air_db = float(settings.get("mastering_air_db", 0.0))
        self.mastering_stereo_width = float(settings.get("mastering_stereo_width", 1.0))
        self.mastering_auto_eq = bool(settings.get("mastering_auto_eq", True))
        self.mastering_low_cut = bool(settings.get("mastering_low_cut", False))
        self.mastering_mp3_bitrate = settings.get("mastering_mp3_bitrate", "320k")
        if self.mastering_mp3_bitrate not in {"192k", "256k", "320k"}:
            self.mastering_mp3_bitrate = "320k"
        # Standard ist das sofort einsatzbereite DSP-Mastering. Eine früher (unbewusst) gespeicherte KI-Engine
        # wird nur beibehalten, wenn sie tatsächlich eingerichtet ist – sonst würde jeder Lauf mit einer
        # Installationsabfrage beginnen.
        self.mastering_engine = settings.get("mastering_engine", "dsp")
        if self.mastering_engine not in {"dsp", "sonicmaster", "damp_ml"}:
            self.mastering_engine = "dsp"
        if self.mastering_engine != "dsp":
            try:
                if self.mastering_engine == "sonicmaster":
                    from core.sonicmaster_manager import sonicmaster_install_status as _status
                else:
                    from core.damp_manager import damp_install_status as _status
                if not bool(_status().get("installed")):
                    self.mastering_engine = "dsp"
            except Exception:
                self.mastering_engine = "dsp"
        if self.mastering_engine not in {"sonicmaster", "damp_ml", "dsp"}:
            self.mastering_engine = "sonicmaster"
        self.mastering_ai_steps = int(settings.get("mastering_ai_steps", 20))
        if self.mastering_ai_steps not in {10, 15, 20}:
            self.mastering_ai_steps = 20
        self.mastering_ai_custom_prompt = str(settings.get("mastering_ai_custom_prompt", ""))[:700]
        self.mastering_quality_guard = bool(settings.get("mastering_quality_guard", True))
        self.mastering_keep_ai_candidate = bool(settings.get("mastering_keep_ai_candidate", False))
        self.mastering_reference_path = str(settings.get("mastering_reference_path", ""))
        self.mastering_ref_match_loudness = bool(settings.get("mastering_ref_match_loudness", True))
        self.mastering_ref_match_width = bool(settings.get("mastering_ref_match_width", True))
        self.obsolete_cleanup_declined = bool(settings.get("obsolete_cleanup_declined", False))
        self.stem_export_format = settings.get("stem_export_format", "wav")
        if self.stem_export_format not in {"wav", "flac", "mp3"}:
            self.stem_export_format = "wav"
        self.create_song_report = bool(settings.get("create_song_report", True))
        self.normalize_input = bool(settings.get("normalize_input", True))
        self.open_output_when_done = bool(settings.get("open_output_when_done", True))
        self.queue_meta: dict[str, dict] = {}
        self.queue_meta_labels: dict[str, Label] = {}
        self.queue_open_buttons: dict[str, object] = {}
        self._probe_slots = threading.Semaphore(3)
        self.task_cards: dict[str, TaskCard] = {}
        self.dashboard_tiles: dict[str, Label] = {}
        self._wrap_after_id = None
        self._current_event_kind = ""
        self.pipeline_started_at: float | None = None
        self.pipeline_units_done = 0
        self.pipeline_units_total = 0
        self.last_song_dirs: dict[str, str] = {}
        self.mastering_dialog = None
        self.mastering_details_expanded = False
        self.partitur_setup_busy = False
        self.partitur_setup_window = None
        self.partitur_setup_label = None
        self.partitur_setup_progress = None
        self.partitur_setup_resume_pipeline = False
        self.partitur_access_blocked = bool(settings.get("partitur_access_blocked", False))
        self.partitur_access_block_reason = str(settings.get("partitur_access_block_reason", ""))[:1800]
        self.sonicmaster_setup_busy = False
        self.sonicmaster_setup_window = None
        self.sonicmaster_setup_label = None
        self.sonicmaster_setup_progress = None
        self.sonicmaster_setup_resume_pipeline = False
        self.catalog_model_download_busy = False
        self.catalog_model_download_window = None
        self.catalog_model_download_label = None
        self.catalog_model_download_progress = None
        self.catalog_model_download_percent = None
        self.catalog_model_download_cancel_event = None
        self.catalog_model_download_cancel_button = None
        self.partitur_setup_model_size = "medium"
        self.damp_setup_busy = False
        self.damp_setup_window = None
        self.damp_setup_label = None
        self.damp_setup_progress = None
        self.damp_setup_resume_pipeline = False
        self.pipeline_detail_window = None
        self.pipeline_detail_current = None
        self.pipeline_detail_subtitle = None
        self.pipeline_detail_progress = None
        self.pipeline_detail_percent = None
        self.pipeline_detail_log = None
        self.pipeline_detail_started_at = None
        self.pipeline_detail_elapsed = None
        self.pipeline_detail_after_id = None
        self.pipeline_detail_lines: list[str] = []
        self.pipeline_detail_phase_text = "Vorbereitung der Verarbeitung ..."
        # Fixed local-first model lifecycle defaults agreed for this project.
        self.model_idle_unload_seconds = int(settings.get("model_idle_unload_seconds", 600))
        # Apply the user's agreed defaults even when upgrading settings from
        # an older build that stored a legacy DirectML-only selection.
        self.gpu_policy = settings.get("gpu_policy", "auto")
        if self.gpu_policy not in {"auto", "cpu", "directml"}:
            self.gpu_policy = "auto"
        self.demucs_provider_mode = {
            "cpu": "cpu", "directml": "directml", "auto": "recommended"
        }[self.gpu_policy]
        self.model_download_policy = "ask"
        self.quality_profile = "max"
        self.ram_reserve_gb = float(settings.get("ram_reserve_gb", 6.0))
        self.local_only = True
        self.allow_model_download_for_run = False
        self.worker_manager = WorkerManager(self.model_idle_unload_seconds)
        self.current_job_store = None
        self.events: queue.Queue = queue.Queue()
        self.worker_thread: threading.Thread | None = None
        self.busy = False
        self.paused = False
        self.cancel_event = threading.Event()
        self.skip_event = threading.Event()
        self.pause_event = threading.Event()
        self.pause_event.set()
        self.active_page = "dashboard"
        self.logo_image = None
        self.hardware_profile = None
        self.total_songs = 0
        self.finished_songs = 0

        icon_path = BRANDING_DIR / "musicripper.ico"
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

        self.grid_columnconfigure(0, minsize=310)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self._enable_drop()
        self.after(120, self._drain_events)
        self._show_page("dashboard")
        self._refresh_hardware()
        self.after(5000, self._check_model_worker_idle)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Control-o>", lambda _event: (self.add_files(), "break")[1])
        self.bind("<Control-Return>", lambda _event: (self.start_pipeline(), "break")[1])
        if self.needs_output_folder_selection:
            self.after(450, self._ask_output_folder_first_run)
        self.after(1200, self._offer_resume_interrupted_jobs)
        self.after(2400, self._offer_obsolete_model_cleanup)

    def _build_sidebar(self):
        side = ctk.CTkFrame(self, width=310, corner_radius=0, fg_color=SIDEBAR)
        side.grid(row=0, column=0, sticky="nsew")
        side.grid_propagate(False)
        if LOGO_PATH.exists():
            try:
                from PIL import Image
                self.logo_image = ctk.CTkImage(Image.open(LOGO_PATH).convert("RGBA"), size=(88, 88))
                Label(side, image=self.logo_image, text="").pack(pady=(18, 4))
            except Exception:
                pass
        Label(side, text="MUSICRIPPER", text_color=TEXT,
              font=ctk.CTkFont(size=26, weight="bold")).pack(pady=(4, 0))
        Label(side, text="BYTEBEAT FLUX  /  AUDIO SUITE",
              text_color=CYAN, font=ctk.CTkFont(size=12, weight="bold")).pack(pady=(0, 10))

        self.nav_buttons = {}
        self.nav_indicators = {}
        for group, items in NAV_GROUPS:
            Label(side, text=group, text_color="#66798F", anchor="w",
                  font=ctk.CTkFont(size=11, weight="bold")).pack(fill="x", padx=24, pady=(10, 2))
            for key, icon, label in items:
                row = ctk.CTkFrame(side, fg_color="transparent", height=40)
                row.pack(fill="x", padx=10, pady=1)
                indicator = ctk.CTkFrame(row, width=4, height=26, corner_radius=2, fg_color="transparent")
                indicator.pack(side="left", padx=(0, 4))
                btn = ctk.CTkButton(
                    row, text=f"{icon}   {label}", anchor="w", height=38, corner_radius=9,
                    fg_color="transparent", hover_color=NAV_HOVER,
                    text_color="#DCE7F3", font=ctk.CTkFont(size=15, weight="bold"),
                    command=lambda page=key: self._show_page(page),
                )
                btn.pack(side="left", fill="x", expand=True)
                self.nav_buttons[key] = btn
                self.nav_indicators[key] = indicator

        footer = ctk.CTkFrame(side, fg_color="transparent")
        footer.pack(side="bottom", fill="x", pady=(0, 14))
        chip(footer, "● LOKAL · OFFLINE-FÄHIG", color=GREEN, fill=PANEL).pack(pady=(0, 6))
        Label(footer, text=f"VERSION {APP_VERSION}  •  WINDOWS / LOCAL",
              text_color="#66798F", font=ctk.CTkFont(size=11, weight="bold")).pack()

    def _build_main(self):
        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew", padx=(24, 26), pady=20)
        self.main.grid_columnconfigure(0, weight=1)
        self.main.grid_rowconfigure(1, weight=1)
        self.main.bind("<Configure>", lambda _event: self._schedule_wrap_update())

        header = ctk.CTkFrame(self.main, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)
        self.page_title = Label(header, text="", text_color=TEXT,
                                       font=ctk.CTkFont(size=33, weight="bold"))
        self.page_title.grid(row=0, column=0, sticky="w")
        self.page_subtitle = Label(header, text="", text_color=CYAN,
                                          font=ctk.CTkFont(size=14))
        self.page_subtitle.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.global_status = Label(header, text="BEREIT", text_color=GREEN, fg_color=PANEL,
                                   corner_radius=10, width=110, height=30,
                                   font=ctk.CTkFont(size=12, weight="bold"))
        self.global_status.grid(row=0, column=1, rowspan=2, sticky="e", padx=8)

        self.page_host = ctk.CTkScrollableFrame(self.main, fg_color="transparent",
                                                corner_radius=0)
        self.page_host.grid(row=1, column=0, sticky="nsew")
        self.page_host.grid_columnconfigure(0, weight=1)

        footer = ctk.CTkFrame(self.main, fg_color=PANEL, corner_radius=12)
        footer.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        footer.grid_columnconfigure(0, weight=1)
        self.global_progress = ctk.CTkProgressBar(footer, height=9,
                                                  progress_color=CYAN, fg_color="#25364A")
        self.global_progress.grid(row=0, column=0, sticky="ew", padx=16, pady=(13, 5))
        self.global_progress.set(0)
        self.model_status_label = Label(
            footer, text="KI-Modell: noch nicht geladen", text_color=MUTED,
            anchor="w", font=ctk.CTkFont(size=11, weight="bold")
        )
        self.model_status_label.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 2))
        self.model_loading_progress = ctk.CTkProgressBar(
            footer, height=5, progress_color=BLUE, fg_color="#25364A"
        )
        self.model_loading_progress.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 5))
        self.model_loading_progress.set(0)
        self.compute_device_label = Label(
            footer, text="Tatsächlich verwendete Recheneinheit: noch keine Verarbeitung", text_color=MUTED,
            anchor="w", font=ctk.CTkFont(size=11, weight="bold")
        )
        self.compute_device_label.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 2))
        self.footer_status = Label(footer, text="Bereit – Audiodateien hinzufügen.",
                                          text_color=MUTED, anchor="w",
                                          font=ctk.CTkFont(size=12))
        self.footer_status.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.progress_details_button = ctk.CTkButton(
            footer, text="Fortschrittsdetails", width=145, height=28,
            fg_color=PANEL_ALT, hover_color="#24415F",
            command=self._show_pipeline_progress_details,
        )
        self.progress_details_button.grid(row=4, column=1, sticky="e", padx=(8, 16), pady=(0, 12))

    def _clear_page(self):
        """Hide the previous page instead of destroying/rebuilding every widget."""
        frame = self._active_page_frame
        if frame is not None:
            try:
                if frame.winfo_exists():
                    frame.pack_forget()
            except Exception:
                pass
        self._active_page_frame = None

    def _show_page(self, page: str):
        self.active_page = page
        self._clear_page()
        for key, nav_button in self.nav_buttons.items():
            nav_button.configure(fg_color=NAV_ACTIVE if key == page else "transparent")
            self.nav_indicators[key].configure(fg_color=CYAN if key == page else "transparent")
        titles = {
            "dashboard": ("Audio-Workflow", "Deine lokale Audio-Workstation – alle Schritte an einem Ort"),
            "stems": ("Stem-Trennung", "Instrumente und Gesang getrennt exportieren"),
            "midi": ("MIDI-Erstellung", "Noten aus isolierten Audiospuren erkennen"),
            "score": ("Partitur / Notenschrift", "MusicXML, ABC-Notation und lesbare Notenliste erzeugen"),
            "mastering": ("Mastering / Soundverbesserung", "Klangbalance, Dynamik und Ziellautheit kontrolliert verbessern"),
            "analysis": ("Musikanalyse", "Tempo, Taktart, Tonart und Akkordverlauf bestimmen"),
            "transcription": ("Transkription", "Gesprochene und gesungene Sprache in Text umwandeln"),
            "hardware": ("Hardware & KI", "Leistung, Speicher und lokale Ausführung"),
            "models": ("KI-Modellverwaltung", "Modelle lokal verwalten und nur bei Bedarf laden"),
            "settings": ("Einstellungen", "Ausgabeordner und lokale Verarbeitung konfigurieren"),
        }
        title, subtitle = titles[page]
        self.page_title.configure(text=title)
        self.page_subtitle.configure(text=subtitle)

        frame = self._page_frames.get(page)
        if frame is not None and frame.winfo_exists():
            frame.pack(fill="both", expand=True)
            self._active_page_frame = frame
            if page == "models":
                self._refresh_model_inventory()
            elif page == "settings":
                self._update_model_root_label()
        else:
            frame = ctk.CTkFrame(self.page_host, fg_color="transparent")
            frame.grid_columnconfigure(0, weight=1)
            frame.pack(fill="both", expand=True)
            self._page_frames[page] = frame
            self._active_page_frame = frame
            original_host = self.page_host
            self.page_host = frame
            try:
                if page == "dashboard":
                    self._page_dashboard()
                elif page in {"stems", "midi", "score", "mastering", "analysis", "transcription"}:
                    self._page_tool(page)
                elif page == "hardware":
                    self._page_hardware()
                elif page == "models":
                    self._page_models()
                elif page == "settings":
                    self._page_settings()
            finally:
                self.page_host = original_host

        self._schedule_wrap_update()

    def _panel(self, parent, title: str, description: str | None = None):
        frame = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=14,
                             border_width=1, border_color=BORDER)
        Label(frame, text=title, text_color=TEXT,
                     font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w", padx=18, pady=(16, 3))
        if description:
            Label(frame, text=description, text_color=MUTED,
                         font=ctk.CTkFont(size=13, weight="bold"), wraplength=920,
                         justify="left").pack(anchor="w", padx=18, pady=(0, 10))
        return frame

    def _page_dashboard(self):
        host = self.page_host
        host.grid_columnconfigure(0, weight=1)

        tiles = ctk.CTkFrame(host, fg_color="transparent")
        tiles.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        tiles.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="tiles")
        for index, (key, caption) in enumerate((("queue", "Songs in der Warteschlange"), ("steps", "Aktive Schritte"),
                                                ("output", "Ausgabeordner"), ("disk", "Freier Speicher"))):
            frame, value_label = stat_tile(tiles, caption, "–", accent=CYAN if index < 2 else TEXT)
            frame.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 6, 0 if index == 3 else 6))
            self.dashboard_tiles[key] = value_label

        # Schritt 1 · Songs
        add_card = step_card(host, 1, "Songs hinzufügen")
        add_card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        drop = ctk.CTkFrame(add_card, fg_color=INSET, corner_radius=12, border_width=2, border_color=BORDER)
        drop.pack(fill="x", padx=18, pady=(6, 16))
        Label(drop, text="⇩", text_color=CYAN, font=ctk.CTkFont(size=30, weight="bold")).pack(pady=(14, 0))
        self.drop_hint = Label(
            drop, text=("Dateien oder Ordner hierher ziehen" if DND_AVAILABLE
                        else "Dateien oder Ordner mit den Buttons hinzufügen"),
            text_color=TEXT, font=ctk.CTkFont(size=15, weight="bold"))
        self.drop_hint.pack()
        Label(drop, text="WAV · MP3 · FLAC · OGG · M4A · AAC · WMA · AIFF · MP4 · MOV · MKV · WEBM  –  "
                         f"Unterordner werden eingelesen · bis zu {MAX_QUEUE_FILES} Songs",
              text_color=MUTED, wraplength=760, justify="center", font=ctk.CTkFont(size=12)).pack(pady=(2, 10))
        row = ctk.CTkFrame(drop, fg_color="transparent")
        row.pack(pady=(0, 16))
        button(row, "Dateien hinzufügen", self.add_files, kind="primary", width=180).pack(side="left", padx=6)
        button(row, "Ordner hinzufügen", self.add_folder, width=180).pack(side="left", padx=6)
        button(row, "Liste leeren", self.clear_queue, kind="danger", width=140,
               fg_color=DANGER_SOFT, hover_color=DANGER_SOFT_HOVER).pack(side="left", padx=6)

        queue_panel = step_card(host, None, "Warteschlange",
                                "Reihenfolge mit ▲ ▼ ändern, mit × entfernen. Größe und Laufzeit werden automatisch ermittelt.")
        queue_panel.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        self.queue_frame = ctk.CTkFrame(queue_panel, fg_color="transparent")
        self.queue_frame.pack(fill="x", padx=14, pady=(0, 12))
        self._render_queue()

        # Schritt 2 · Verarbeitung
        pipeline = step_card(host, 2, "Was soll mit jedem Song passieren?",
                             "Klicke auf eine Karte, um einen Schritt ein- oder auszuschalten – oder wähle eine Schnellauswahl.")
        pipeline.grid(row=3, column=0, sticky="ew", pady=(0, 12))
        preset_row = ctk.CTkFrame(pipeline, fg_color="transparent")
        preset_row.pack(fill="x", padx=18, pady=(0, 8))
        Label(preset_row, text="Schnellauswahl:", text_color=MUTED,
              font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(0, 8))
        for name in PRESETS:
            button(preset_row, name, lambda n=name: self._apply_preset(n), height=30, size=12,
                   corner_radius=15).pack(side="left", padx=3)
        self.task_vars = {}
        self.task_cards = {}
        task_row = ctk.CTkFrame(pipeline, fg_color="transparent")
        task_row.pack(fill="x", padx=18, pady=(2, 16))
        task_row.grid_columnconfigure((0, 1, 2), weight=1, uniform="cards")
        for i, (key, icon, label, description) in enumerate(TASK_DEFS):
            var = ctk.BooleanVar(value=self.task_selection[key])
            self.task_vars[key] = var
            card = TaskCard(task_row, icon=icon, title=label, description=description, variable=var,
                            on_toggle=lambda k=key, v=var: self._on_task_selection_changed(k, v))
            card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=5, pady=5)
            self.task_cards[key] = card

        # Schritt 3 · Start
        start = step_card(host, 3, "Verarbeitung starten")
        start.grid(row=4, column=0, sticky="ew", pady=(0, 12))
        actions = ctk.CTkFrame(start, fg_color="transparent")
        actions.pack(fill="x", padx=18, pady=(6, 10))
        self.start_button = button(actions, "▶  Verarbeitung starten", self.start_pipeline, kind="primary",
                                   height=46, width=230, size=16)
        self.start_button.pack(side="left", padx=(0, 8))
        self.pause_button = button(actions, "Ⅱ  Pause", self.toggle_pause, height=46, width=120, state="disabled")
        self.pause_button.pack(side="left", padx=8)
        self.skip_button = button(actions, "Überspringen", self.skip_current, height=46, width=130, state="disabled")
        self.skip_button.pack(side="left", padx=8)
        self.cancel_button = button(actions, "Abbrechen", self.cancel_pipeline, kind="danger", height=46,
                                    width=120, state="disabled")
        self.cancel_button.pack(side="left", padx=8)

        options = ctk.CTkFrame(start, fg_color="transparent")
        options.pack(fill="x", padx=18, pady=(0, 6))
        self.report_var = ctk.BooleanVar(value=self.create_song_report)
        ctk.CTkCheckBox(options, text="Songblatt erstellen (HTML + Markdown)", variable=self.report_var,
                        command=self._on_dashboard_options_changed, text_color=TEXT,
                        fg_color=BLUE, hover_color=BLUE_HOVER).pack(side="left", padx=(0, 22))
        self.open_done_var = ctk.BooleanVar(value=self.open_output_when_done)
        ctk.CTkCheckBox(options, text="Ausgabeordner nach Abschluss anbieten", variable=self.open_done_var,
                        command=self._on_dashboard_options_changed, text_color=TEXT,
                        fg_color=BLUE, hover_color=BLUE_HOVER).pack(side="left")

        out_row = ctk.CTkFrame(start, fg_color="transparent")
        out_row.pack(fill="x", padx=18, pady=(6, 16))
        out_row.grid_columnconfigure(0, weight=1)
        self.dashboard_output_label = Label(out_row, text=f"Ausgabe: {self.output_root}", text_color=MUTED,
                                            wraplength=560, anchor="w", justify="left")
        self.dashboard_output_label.grid(row=0, column=0, sticky="w")
        button(out_row, "Ordner öffnen", self.open_output_folder, height=32, size=12).grid(row=0, column=1, padx=4)
        button(out_row, "Ordner ändern", self.choose_output_folder, height=32, size=12).grid(row=0, column=2, padx=(4, 0))

        hardware = step_card(host, None, "Systemstatus",
                             "Die KI wird lokal ausgeführt. Die Hardware-Erkennung zeigt, ob CPU oder GPU tatsächlich genutzt werden kann.")
        hardware.grid(row=5, column=0, sticky="ew", pady=(0, 18))
        self.dashboard_hardware_text = ctk.CTkTextbox(
            hardware, height=130, fg_color=INSET, text_color=TEXT,
            font=ctk.CTkFont(size=13, weight="bold"), corner_radius=10
        )
        self.dashboard_hardware_text.pack(fill="both", expand=True, padx=18, pady=(4, 16))
        self.dashboard_hardware_text.insert("end", "Hardware-Erkennung läuft ...")
        self.dashboard_hardware_text.configure(state="disabled")
        self._render_hardware_summary()
        self._refresh_dashboard_stats()

    def _page_tool(self, tool: str):
        descriptions = {
            "stems": ("Qualitätsmodus", "HT-Demucs FT ist die Voreinstellung für die bestmögliche 4-Stem-Trennung (Gesang, Drums, Bass, Other). Für separate Piano- und Gitarrenspuren steht HT-Demucs 6s bereit. Bei gleichzeitiger MIDI-Erstellung kann dafür ein zusätzlicher 6-Stem-Durchlauf nötig sein."),
            "midi": ("Verbesserte Notenerkennung", "Basic Pitch benötigt ein separates ONNX-Modell, das du nach deiner Zustimmung herunterladen kannst. Für mehrstimmige Partitur-Erkennung kann zusätzlich MuScriptor eingerichtet werden."),
            "score": ("Partitur-Export", "MuScriptor erkennt mehrere Instrumente gleichzeitig. MusicRipper exportiert daraus MusicXML, ABC-Notation und eine lesbare Notenliste. Die KI wird beim ersten Bedarf automatisch eingerichtet."),
            "mastering": ("Mastering-Einstellungen", "Wähle ein Klangprofil und stelle Intensität, Ziellautheit und MP3-Qualität ein. Das Original bleibt unangetastet."),
            "analysis": ("Analysequalität", "Die Analyse nutzt Librosa für Tempo, Taktart, Tonart und Akkordschätzung. Akkorde und Taktart sind Schätzungen und können bei dicht gemischten Songs abweichen."),
            "transcription": ("Sprachmodell", "Whisper läuft lokal auf dem PC. Large-v3-turbo ist genauer als kleine Modelle, benötigt aber mehr Zeit und Speicher."),
        }
        title, desc = descriptions[tool]
        panel = self._panel(self.page_host, title, desc)
        panel.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        if tool == "stems":
            Label(panel, text="1 · Trennmodell", text_color=TEXT,
                         font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=18, pady=(2, 4))
            Label(panel, text="HT-Demucs FT: ausgewogene 4-Stem-Qualität. HT-Demucs 6s ergänzt Gitarre und Klavier. Das einfachere HT-Demucs ist eine schnellere Alternative.",
                         text_color=MUTED, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 6))
            self.stem_model_var = ctk.StringVar(value=self.stem_model_name)
            ctk.CTkOptionMenu(panel, variable=self.stem_model_var,
                             values=["htdemucs_ft", "htdemucs_6s", "htdemucs"],
                             command=self._on_stem_model_change,
                             width=260).pack(anchor="w", padx=18, pady=(0, 14))
            Label(panel, text="2 · Welche Spuren sollen gespeichert werden?", text_color=TEXT,
                         font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=18, pady=(0, 4))
            Label(panel, text="Wähle eine Voreinstellung mit einem Klick. MusicRipper berechnet die nötigen Quellen, speichert aber nur die gewählten Ausgabedateien.",
                         text_color=MUTED, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 8))
            stem_mode_labels = {
                "Instrumental": "instrumental",
                "Nur Gesang": "vocals",
                "Gesang + Instrumental": "vocals_instrumental",
                "Alle Stems": "all_stems",
                "Eigene Auswahl": "custom",
            }
            current_stem_mode_label = next((label for label, key in stem_mode_labels.items() if key == self.stem_output_mode), "Alle Stems")
            self.stem_output_mode_var = ctk.StringVar(value=current_stem_mode_label)
            ctk.CTkSegmentedButton(
                panel, values=list(stem_mode_labels), variable=self.stem_output_mode_var,
                command=lambda label: self._on_stem_output_mode_change(stem_mode_labels[label], label),
                selected_color=BLUE, selected_hover_color="#238BEA",
            ).pack(fill="x", padx=18, pady=(0, 10))
            self.stem_output_help = Label(panel, text="", text_color=CYAN, wraplength=850, justify="left")
            self.stem_output_help.pack(anchor="w", padx=18, pady=(0, 8))
            self.stem_custom_frame = ctk.CTkFrame(panel, fg_color=PANEL_ALT, corner_radius=9)
            self.stem_custom_vars = {}
            custom_choices = [
                ("instrumental", "Instrumental-Mix"), ("vocals", "Gesang / Vocals"),
                ("drums", "Schlagzeug / Drums"), ("bass", "Bass"),
                ("other", "Sonstige Instrumente"), ("guitar", "Gitarre · nur 6-Stem-Modell"),
                ("piano", "Klavier · nur 6-Stem-Modell"),
            ]
            for choice_index, (key, label) in enumerate(custom_choices):
                variable = ctk.BooleanVar(value=key in self.stem_custom_outputs)
                self.stem_custom_vars[key] = variable
                ctk.CTkCheckBox(
                    self.stem_custom_frame, text=label, variable=variable,
                    command=lambda item=key, var=variable: self._on_stem_custom_output_change(item, var),
                    text_color=TEXT,
                ).grid(row=choice_index // 2, column=choice_index % 2, sticky="w", padx=12, pady=7)
            if self.stem_output_mode == "custom":
                self.stem_custom_frame.pack(fill="x", padx=18, pady=(0, 12))
            self._update_stem_output_help()
            Label(panel, text="Dateiformat der gespeicherten Stems", text_color=MUTED,
                  font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=18, pady=(0, 3))
            self.stem_format_var = ctk.StringVar(value=next(
                (label for label, key in STEM_FORMAT_LABELS.items() if key == self.stem_export_format),
                next(iter(STEM_FORMAT_LABELS))))
            ctk.CTkOptionMenu(panel, variable=self.stem_format_var, values=list(STEM_FORMAT_LABELS),
                              command=self._on_stem_format_change, width=420).pack(anchor="w", padx=18, pady=(4, 12))
            Label(panel, text="Intern wird immer verlustfrei als WAV gearbeitet; die Umwandlung erfolgt erst nach Abschluss aller Schritte eines Songs.",
                  text_color=MUTED, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 12))
            Label(panel, text="Stem-Engine", text_color=MUTED,
                         font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=18, pady=(0, 3))
            stem_engine_labels = {
                "PyTorch Demucs · CPU (empfohlen, unabhängig von ONNX)": "torch",
                "Automatisch · ONNX, bei Fehler PyTorch-CPU": "auto",
                "ONNX / DirectML erzwingen": "onnx",
            }
            current_stem_engine = next((label for label, key in stem_engine_labels.items() if key == self.stem_engine),
                                       "PyTorch Demucs · CPU (empfohlen, unabhängig von ONNX)")
            self.stem_engine_var = ctk.StringVar(value=current_stem_engine)
            ctk.CTkOptionMenu(panel, variable=self.stem_engine_var, values=list(stem_engine_labels),
                               command=lambda label: self._on_stem_engine_change(stem_engine_labels[label]),
                               width=420).pack(anchor="w", padx=18, pady=(4, 12))
            Label(panel, text="PyTorch-CPU benötigt ggf. einen zusätzlichen Modell-Download (nur nach Bestätigung). Bei defekter ONNX-Runtime wechselt der Automatikmodus auf diese Engine; GPU wird nicht verwendet und die CPU-Threadzahl wird auf maximal 4 begrenzt.",
                         text_color=ORANGE, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 12))
            Label(panel, text="Rechenmodus", text_color=MUTED,
                         font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=18, pady=(0, 3))
            provider_labels = {
                "Automatisch testen (CPU-Fallback)": "recommended",
                "DirectML / GPU fest testen": "directml",
                "CPU verwenden": "cpu",
            }
            current_provider_label = next(
                (label for label, value in provider_labels.items() if value == self.demucs_provider_mode),
                "Automatisch testen (CPU-Fallback)",
            )
            self.demucs_provider_var = ctk.StringVar(value=current_provider_label)
            ctk.CTkOptionMenu(
                panel, variable=self.demucs_provider_var,
                values=list(provider_labels), width=340,
                command=lambda label: self._on_demucs_provider_change(provider_labels[label], label),
            ).pack(anchor="w", padx=18, pady=(4, 12))
            Label(panel, text="Qualitätsvoreinstellung: htdemucs_ft. Dieses Modell benötigt beim ersten Einsatz ggf. einen zusätzlichen Download (ca. 660 MB). Automatisch testen nutzt einen verfügbaren GPU-Provider zuerst und wechselt bei Speicherproblemen mit demselben Modell auf CPU.",
                         text_color=ORANGE, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 16))
        elif tool == "score":
            Label(panel, text="Transkriptionsmodell für die Partitur", text_color=MUTED,
                         font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=18)
            score_label = next((name for name, key in SCORE_MODEL_OPTIONS.items() if key == self.score_model),
                               "MuScriptor Medium (Qualität, CPU)")
            self.score_model_var = ctk.StringVar(value=score_label)
            ctk.CTkOptionMenu(
                panel, variable=self.score_model_var, values=list(SCORE_MODEL_OPTIONS),
                command=self._on_score_model_change, width=390, height=40,
                font=ctk.CTkFont(size=14, weight="bold")
            ).pack(anchor="w", padx=18, pady=(6, 10))
            if self.score_model.startswith("muscriptor"):
                from core.model_manager import find_partitur_weights
                model_size = "small" if self.score_model.endswith("small") else "medium"
                package_ready = importlib.util.find_spec("muscriptor") is not None
                weights_ready = find_partitur_weights(model_size) is not None
                if package_ready and weights_ready:
                    info_text = "MuScriptor ist lokal eingerichtet. Die mehrstimmige Erkennung und der Export nach MusicXML, ABC und TXT laufen lokal."
                    info_color = GREEN
                else:
                    info_text = "MuScriptor ist noch nicht vollständig eingerichtet. Beim ersten Start fragt MusicRipper nach deiner Zustimmung und übernimmt Installation sowie Modelldownload im Hintergrund."
                    info_color = ORANGE
                Label(panel, text=info_text, text_color=info_color, wraplength=900,
                             justify="left").pack(anchor="w", padx=18, pady=(0, 10))
                ctk.CTkButton(panel, text="KI-Partitur jetzt einrichten", fg_color=BLUE,
                              command=lambda: self._prompt_partitur_setup(model_size, resume_pipeline=False)
                              ).pack(anchor="w", padx=18, pady=(0, 16))
            else:
                Label(panel, text="Basic Pitch benötigt ein separates ONNX-Modell. MusicRipper lädt es nur nach deiner Zustimmung in deinen gewählten Modellordner und prüft die SHA-256-Prüfsumme.",
                             text_color=ORANGE, wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 16))
                ctk.CTkButton(panel, text="Basic-Pitch-Modell herunterladen", fg_color=BLUE,
                              command=lambda: self._install_catalog_model("basic_pitch")
                              ).pack(anchor="w", padx=18, pady=(0, 16))
        elif tool == "mastering":
            Label(panel, text="Die Mastering-Einstellungen öffnen sich beim Aktivieren des Schritts oder über den Button. Das Ergebnis wird immer als separate WAV- und MP3-Datei gespeichert.",
                         text_color=GREEN, wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 10))
            ctk.CTkButton(panel, text="Mastering-Einstellungen öffnen", fg_color=BLUE,
                          command=self._open_mastering_settings).pack(anchor="w", padx=18, pady=(0, 16))
        elif tool == "midi":
            Label(panel, text="Stem-gestützte Erkennung ist aktiv. Das Demucs-6-Stem-Modell wird vor Basic Pitch ausgeführt.",
                         text_color=GREEN, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 16))
        elif tool == "transcription":
            Label(panel, text="Transkriptionsengine", text_color=MUTED).pack(anchor="w", padx=18)
            engine_names = {
                "Qwen3-ASR 1.7B · Gesang & Musik (empfohlen)": "qwen3-asr",
                "Whisper · Large-v3-Turbo / Large-v3": "whisper",
            }
            current_engine_label = next((name for name, key in engine_names.items() if key == self.transcription_engine), next(iter(engine_names)))
            self.transcription_engine_var = ctk.StringVar(value=current_engine_label)
            ctk.CTkOptionMenu(panel, variable=self.transcription_engine_var, values=list(engine_names),
                             command=self._on_transcription_engine_change, width=420).pack(anchor="w", padx=18, pady=(4, 12))
            Label(panel, text="Modell", text_color=MUTED).pack(anchor="w", padx=18)
            model_choices = (["qwen3-asr-1.7b", "qwen3-asr-0.6b"] if self.transcription_engine == "qwen3-asr"
                             else ["large-v3-turbo", "large-v3", "medium"])
            if self.whisper_model_name not in model_choices:
                self.whisper_model_name = model_choices[0]
            model_display = ({"qwen3-asr-1.7b": "Qwen3-ASR 1.7B · bessere Song-/Gesangserkennung",
                             "qwen3-asr-0.6b": "Qwen3-ASR 0.6B · kleiner und schneller"}
                            if self.transcription_engine == "qwen3-asr" else
                            {"large-v3-turbo": "Whisper Large-v3-Turbo · schnell / guter Kompromiss",
                             "large-v3": "Whisper Large-v3 · Qualitätsalternative, langsamer",
                             "medium": "Whisper Medium · RAM-schonender"})
            self.whisper_model_var = ctk.StringVar(value=model_display.get(self.whisper_model_name, self.whisper_model_name))
            self.whisper_model_menu = ctk.CTkOptionMenu(
                panel, variable=self.whisper_model_var, values=list(model_display.values()),
                command=self._on_transcription_model_change, width=480)
            self.whisper_model_menu.pack(anchor="w", padx=18, pady=(4, 12))
            Label(panel, text="Erkennungssprache", text_color=MUTED).pack(anchor="w", padx=18)
            language_options = {"Deutsch (empfohlen für deutsche Songs)": "de", "Englisch": "en", "Automatisch erkennen": "auto"}
            language_label = next((k for k, v in language_options.items() if v == self.transcription_language), "Deutsch (empfohlen für deutsche Songs)")
            self.transcription_language_var = ctk.StringVar(value=language_label)
            ctk.CTkOptionMenu(panel, variable=self.transcription_language_var, values=list(language_options),
                              command=lambda value: self._set_transcription_language(language_options.get(value, "de")),
                              width=360).pack(anchor="w", padx=18, pady=(4, 10))
            self.transcription_vocal_var = ctk.BooleanVar(value=self.transcription_auto_vocals)
            ctk.CTkCheckBox(panel, text="Gesang vor Transkription isolieren (Demucs-Stem-Schritt automatisch hinzufügen; langsamer, kann Lyrics verbessern)",
                            variable=self.transcription_vocal_var, command=self._set_transcription_vocals,
                            text_color=TEXT).pack(anchor="w", padx=18, pady=(0, 10))
            Label(panel, text="Wenn Stem-Trennung bereits im Auftrag aktiviert ist, nutzt MusicRipper die gespeicherte Vocal-Spur automatisch. Ohne Vocal-Spur wird der Mix transkribiert.",
                         text_color=MUTED, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 8))
            self.transcription_model_status = Label(panel, text="Modellstatus wird geprüft ...", text_color=MUTED,
                                                           wraplength=850, justify="left")
            self.transcription_model_status.pack(anchor="w", padx=18, pady=(0, 8))
            qwen_buttons = ctk.CTkFrame(panel, fg_color="transparent")
            qwen_buttons.pack(fill="x", padx=18, pady=(0, 12))
            ctk.CTkButton(qwen_buttons, text="Qwen-Engine installieren / prüfen", fg_color=BLUE,
                          command=self._prompt_qwen_setup, width=260).pack(side="left", padx=(0, 8))
            ctk.CTkButton(qwen_buttons, text="Ausgewähltes Modell herunterladen / prüfen", fg_color=PANEL_ALT,
                          command=self._download_selected_transcription_model, width=300).pack(side="left")
            self._refresh_transcription_model_status()
        else:
            Label(panel, text="Analyse wird als JSON-Bericht pro Song gespeichert.",
                         text_color=GREEN).pack(anchor="w", padx=18, pady=(0, 16))

        info = self._panel(self.page_host, "IM WORKFLOW AKTIVIEREN",
                           "Die Navigation startet keine Verarbeitung. Aktiviere den passenden Schritt im Dashboard und starte dort den gesamten Auftrag.")
        info.grid(row=1, column=0, sticky="ew", pady=12)
        ctk.CTkButton(info, text="Zum Dashboard", fg_color=BLUE,
                      command=lambda: self._show_page("dashboard")).pack(anchor="w", padx=18, pady=(0, 16))

    def _prompt_qwen_setup(self, *, resume_pipeline: bool = False, resume_download_model: str | None = None):
        """Install the optional Qwen ASR runtime only after explicit approval."""
        self._qwen_resume_pipeline = bool(resume_pipeline)
        self._qwen_resume_download_model = resume_download_model
        if importlib.util.find_spec("qwen_asr") is not None:
            resume_model = getattr(self, "_qwen_resume_download_model", None)
            self._qwen_resume_download_model = None
            if resume_model:
                self.after(150, lambda model_id=resume_model: self._install_catalog_model(model_id))
            else:
                messagebox.showinfo("Qwen3-ASR", "Die Engine ist installiert. Wähle das gewünschte Modell und klicke auf „Ausgewähltes Modell herunterladen / prüfen“.")
            self._refresh_transcription_model_status()
            return
        if not messagebox.askyesno(
            "Qwen3-ASR einrichten",
            "Die optionale Qwen3-ASR/PyTorch-Komponente wird in der MusicRipper-Umgebung installiert.\n\n"
            "Der Download kann mehrere GB groß sein und CPU-/RAM-abhängige Pakete enthalten.\n"
            "Nur fortfahren, wenn du zustimmst.",
        ):
            return
        uv = shutil.which("uv")
        if not uv:
            messagebox.showerror("Qwen3-ASR", "uv wurde nicht gefunden. Bitte uv installieren und erneut versuchen.")
            return
        window = ctk.CTkToplevel(self)
        window.title("MusicRipper – Qwen3-ASR Setup")
        window.geometry("520x190")
        window.minsize(420, 160)
        window.transient(self)
        Label(window, text="Qwen3-ASR wird eingerichtet", font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w", padx=20, pady=(18, 8))
        label = Label(window, text="uv sync --extra qwen-asr läuft …", wraplength=470, justify="left")
        label.pack(fill="x", padx=20, pady=8)
        bar = ctk.CTkProgressBar(window, mode="indeterminate")
        bar.pack(fill="x", padx=20, pady=8)
        bar.start()
        ctk.CTkButton(window, text="Minimieren", command=window.iconify, width=110).pack(anchor="e", padx=20, pady=(4, 14))
        window.protocol("WM_DELETE_WINDOW", window.iconify)
        def install():
            try:
                python_exe = str(BASE_DIR / ".venv" / "Scripts" / "python.exe")
                if not Path(python_exe).exists() and not getattr(sys, "frozen", False) and Path(sys.executable).exists():
                    python_exe = sys.executable      # z. B. bei "uv run" oder anderer venv-Lage
                if not Path(python_exe).exists() or getattr(sys, "frozen", False):
                    raise RuntimeError("MusicRipper .venv wurde nicht gefunden (oder die Anwendung läuft als EXE). "
                                       "Bitte im Projektordner uv sync --extra qwen-asr ausführen.")
                cpu_torch = subprocess.run(
                    [uv, "pip", "install", "--python", python_exe, "torch",
                     "--index-url", "https://download.pytorch.org/whl/cpu"],
                    cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace")
                if cpu_torch.returncode != 0:
                    detail = (cpu_torch.stdout + "\n" + cpu_torch.stderr).strip()[-3500:]
                    self.events.put(("qwen_setup_done", False, "CPU-PyTorch-Installation fehlgeschlagen:\n" + detail))
                    return
                packages = subprocess.run(
                    [uv, "pip", "install", "--python", python_exe, "qwen-asr", "transformers", "accelerate"],
                    cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace")
                detail = (cpu_torch.stdout + "\n" + cpu_torch.stderr + "\n" + packages.stdout + "\n" + packages.stderr).strip()[-3500:]
                self.events.put(("qwen_setup_done", packages.returncode == 0, detail))
            except Exception as exc:
                self.events.put(("qwen_setup_done", False, f"{type(exc).__name__}: {exc}"))
        threading.Thread(target=install, name="MusicRipper-Qwen-Setup", daemon=True).start()
        self._qwen_setup_window = window
        self._qwen_setup_label = label
        self._qwen_setup_bar = bar

    def _on_transcription_model_change(self, label: str):
        labels = {
            "Qwen3-ASR 1.7B · bessere Song-/Gesangserkennung": "qwen3-asr-1.7b",
            "Qwen3-ASR 0.6B · kleiner und schneller": "qwen3-asr-0.6b",
            "Whisper Large-v3-Turbo · schnell / guter Kompromiss": "large-v3-turbo",
            "Whisper Large-v3 · Qualitätsalternative, langsamer": "large-v3",
            "Whisper Medium · RAM-schonender": "medium",
        }
        self.whisper_model_name = labels.get(label, label)
        self._save_mastering_settings()
        self._refresh_transcription_model_status()

    def _download_qwen_model(self, model_id: str):
        if importlib.util.find_spec("qwen_asr") is None:
            if messagebox.askyesno(
                "Qwen-Engine fehlt",
                "Die Qwen-Engine ist noch nicht installiert. Soll zuerst die CPU-Engine installiert "
                "und anschließend das ausgewählte Modell heruntergeladen werden?",
            ):
                self._prompt_qwen_setup(resume_download_model=model_id)
            return
        self._install_catalog_model(model_id)

    def _on_transcription_engine_change(self, label: str):
        mapping = {"Qwen3-ASR 1.7B · Gesang & Musik (empfohlen)": "qwen3-asr", "Whisper · Large-v3-Turbo / Large-v3": "whisper"}
        self.transcription_engine = mapping.get(label, "whisper")
        allowed = ["large-v3-turbo", "large-v3", "medium"] if self.transcription_engine == "whisper" else ["qwen3-asr-1.7b", "qwen3-asr-0.6b"]
        if self.whisper_model_name not in allowed:
            self.whisper_model_name = allowed[0]
        if hasattr(self, "whisper_model_var") and hasattr(self, "whisper_model_menu"):
            if self.transcription_engine == "qwen3-asr":
                display = ["Qwen3-ASR 1.7B · bessere Song-/Gesangserkennung", "Qwen3-ASR 0.6B · kleiner und schneller"]
                selected_display = {
                    "qwen3-asr-1.7b": display[0], "qwen3-asr-0.6b": display[1]
                }.get(self.whisper_model_name, display[0])
                self.whisper_model_var.set(selected_display)
                self.whisper_model_menu.configure(values=display)
            else:
                display_whisper = {"large-v3-turbo": "Whisper Large-v3-Turbo · schnell / guter Kompromiss",
                                  "large-v3": "Whisper Large-v3 · Qualitätsalternative, langsamer",
                                  "medium": "Whisper Medium · RAM-schonender"}
                values = list(display_whisper.values())
                self.whisper_model_var.set(display_whisper.get(self.whisper_model_name, values[0]))
                self.whisper_model_menu.configure(values=values)
        self._save_mastering_settings()
        self._refresh_transcription_model_status()

    def _set_transcription_language(self, language: str):
        self.transcription_language = language
        self._save_mastering_settings()

    def _set_transcription_vocals(self):
        self.transcription_auto_vocals = bool(self.transcription_vocal_var.get())
        self.transcription_use_vocals = True
        self._save_mastering_settings()

    def _refresh_transcription_model_status(self):
        label = getattr(self, "transcription_model_status", None)
        if label is None:
            return
        try:
            from core.model_downloads import model_download_state
            model_id = (f"qwen3-asr:{'1.7b' if self.whisper_model_name == 'qwen3-asr-1.7b' else '0.6b'}"
                        if self.transcription_engine == "qwen3-asr" else f"whisper:{self.whisper_model_name}")
            ready, size, detail = model_download_state(model_id)
            engine_ready = importlib.util.find_spec("qwen_asr") is not None if self.transcription_engine == "qwen3-asr" else importlib.util.find_spec("faster_whisper") is not None
            text = f"Engine: {'installiert' if engine_ready else 'fehlt'} · Modell: {'vollständig lokal' if ready else 'nicht vollständig lokal'} · {detail} · Speicher: {size / (1024**3):.2f} GB"
            label.configure(text=text, text_color=GREEN if ready and engine_ready else ORANGE)
        except Exception as exc:
            label.configure(text=f"Modellstatus konnte nicht geprüft werden: {exc}", text_color=ORANGE)

    def _download_selected_transcription_model(self):
        if self.transcription_engine == "qwen3-asr":
            model_id = "qwen3-asr:1.7b" if self.whisper_model_name == "qwen3-asr-1.7b" else "qwen3-asr:0.6b"
            if importlib.util.find_spec("qwen_asr") is None:
                self._prompt_qwen_setup(resume_download_model=model_id)
                return
        else:
            model_id = f"whisper:{self.whisper_model_name}"
        self._install_catalog_model(model_id)

    def _save_mastering_settings(self):
        settings = _read_settings()
        settings.update({
            "score_model": self.score_model,
            "mastering_mode": self.mastering_mode,
            "mastering_intensity": self.mastering_intensity,
            "mastering_target_lufs": self.mastering_target_lufs,
            "mastering_true_peak_db": self.mastering_true_peak_db,
            "mastering_dynamics_mode": self.mastering_dynamics_mode,
            "mastering_bass_db": self.mastering_bass_db,
            "mastering_low_mid_db": self.mastering_low_mid_db,
            "mastering_presence_db": self.mastering_presence_db,
            "mastering_air_db": self.mastering_air_db,
            "mastering_stereo_width": self.mastering_stereo_width,
            "mastering_auto_eq": self.mastering_auto_eq,
            "mastering_low_cut": self.mastering_low_cut,
            "mastering_mp3_bitrate": self.mastering_mp3_bitrate,
            "mastering_engine": self.mastering_engine,
            "mastering_ai_steps": self.mastering_ai_steps,
            "mastering_ai_custom_prompt": self.mastering_ai_custom_prompt,
            "mastering_quality_guard": self.mastering_quality_guard,
            "mastering_keep_ai_candidate": self.mastering_keep_ai_candidate,
            "stem_model": self.stem_model_name,
            "stem_engine": self.stem_engine,
            "stem_output_mode": self.stem_output_mode,
            "stem_custom_outputs": list(self.stem_custom_outputs),
            "mastering_reference_path": self.mastering_reference_path,
            "mastering_ref_match_loudness": self.mastering_ref_match_loudness,
            "mastering_ref_match_width": self.mastering_ref_match_width,
            "obsolete_cleanup_declined": self.obsolete_cleanup_declined,
            "stem_export_format": self.stem_export_format,
            "create_song_report": self.create_song_report,
            "normalize_input": self.normalize_input,
            "open_output_when_done": self.open_output_when_done,
            "demucs_provider_mode": self.demucs_provider_mode,
            "whisper_model": self.whisper_model_name,
            "transcription_engine": self.transcription_engine,
            "transcription_language": self.transcription_language,
            "transcription_use_vocals": self.transcription_use_vocals,
            "transcription_auto_vocals": self.transcription_auto_vocals,
            "model_idle_unload_seconds": self.model_idle_unload_seconds,
            "gpu_policy": self.gpu_policy,
            "model_download_policy": self.model_download_policy,
            "quality_profile": self.quality_profile,
            "ram_reserve_gb": self.ram_reserve_gb,
            "local_only": True,
            "model_folder": str(self.model_root),
        })
        _write_settings(settings)

    def _offer_resume_interrupted_jobs(self):
        """Nach Absturz/Stromausfall: unterbrochene Songs wieder in die Warteschlange legen."""
        if self.busy:
            return
        try:
            from core.job_store import claim_interrupted_jobs, prune_old_journals, resumable_sources
            prune_old_journals()
            claimed = claim_interrupted_jobs()
        except Exception:
            log_exception("Prüfung auf unterbrochene Aufträge fehlgeschlagen")
            return
        for job in claimed:                      # neueste zuerst; nur ein Angebot pro Start
            sources = resumable_sources(job)
            tasks = [key for key in job.get("tasks", []) if key in self.task_selection]
            if not sources:
                continue
            labels = {key: label for key, _icon, label, _desc in TASK_DEFS}
            names = ", ".join(Path(x).name for x in sources[:4]) + (" …" if len(sources) > 4 else "")
            if messagebox.askyesno(
                    "Unterbrochene Verarbeitung gefunden",
                    f"Die letzte Verarbeitung wurde nicht beendet (Absturz, Stromausfall oder Programm geschlossen).\n\n"
                    f"Nicht fertige Songs ({len(sources)}): {names}\n"
                    f"Schritte: {', '.join(labels[key] for key in tasks) or 'wie zuvor'}\n\n"
                    "Songs wieder in die Warteschlange legen und die Schritte vorauswählen?\n"
                    "(Die Verarbeitung startet erst, wenn du auf „Verarbeitung starten“ klickst.)"):
                self._add_paths([Path(x) for x in sources])
                if tasks:
                    for key in self.task_selection:
                        self.task_selection[key] = key in tasks
                        variable = self.task_vars.get(key)
                        if variable is not None:
                            variable.set(key in tasks)
                        card = self.task_cards.get(key)
                        if card is not None:
                            card.refresh()
                    self._refresh_dashboard_stats()
            break

    def _offer_obsolete_model_cleanup(self):
        """Früher heruntergeladene, nicht mehr unterstützte Mastering-Modelle (ITO-Master, SIREN) aufräumen."""
        if self.busy or self.obsolete_cleanup_declined:
            return
        try:
            from core.model_cleanup import find_obsolete_models, remove_obsolete_models, size_label
            items = find_obsolete_models(self.model_root)
        except Exception:
            log_exception("Prüfung auf nicht mehr unterstützte Modelle fehlgeschlagen")
            return
        if not items:
            return
        listing = "\n".join(f"•  {item.name}  ({size_label(item.size_bytes)})" for item in items)
        total = size_label(sum(item.size_bytes for item in items))
        if messagebox.askyesno(
                "Nicht mehr verwendete Modelle gefunden",
                "Diese früher heruntergeladenen Mastering-Modelle werden von MusicRipper nicht mehr unterstützt "
                f"(sie ließen sich nie ausführen):\n\n{listing}\n\nSie belegen {total}.\n"
                f"Ordner: {self.model_root}\n\nJetzt löschen und Speicher freigeben?"):
            freed, errors = remove_obsolete_models(self.model_root, items)
            self._set_status(f"{size_label(freed)} Speicher freigegeben.")
            if errors:
                messagebox.showwarning("Aufräumen", "Nicht alles konnte gelöscht werden:\n" + "\n".join(errors))
        else:
            self.obsolete_cleanup_declined = True
            self._save_mastering_settings()

    def _on_stem_format_change(self, label: str):
        self.stem_export_format = STEM_FORMAT_LABELS.get(label, "wav")
        self._save_mastering_settings()
        self._set_status(f"Stem-Ausgabeformat: {self.stem_export_format.upper()}")

    def _on_normalize_toggle(self):
        self.normalize_input = bool(self.normalize_var.get())
        self._save_mastering_settings()

    def _set_report_option(self, value: bool):
        self.create_song_report = value
        for name in ("report_var", "settings_report_var"):
            variable = getattr(self, name, None)
            if variable is not None:
                variable.set(value)
        self._save_mastering_settings()

    def export_diagnostics_dialog(self):
        target = filedialog.asksaveasfilename(
            title="Diagnosepaket speichern", defaultextension=".zip",
            initialfile=f"MusicRipper_Diagnose_{datetime.now():%Y%m%d_%H%M}.zip",
            filetypes=[("ZIP-Archiv", "*.zip")])
        if not target:
            return
        try:
            bundle = export_diagnostics(target, settings=_read_settings(),
                                        extra={"hardware": self.hardware_profile or {},
                                               "model_root": str(self.model_root)})
            self._set_status(f"Diagnosepaket gespeichert: {bundle}")
            messagebox.showinfo("Diagnosepaket erstellt", f"Gespeichert unter:\n{bundle}")
        except Exception as exc:
            log_exception("Diagnosepaket konnte nicht erstellt werden")
            messagebox.showerror("Diagnosepaket", f"Das Paket konnte nicht erstellt werden:\n{exc}")

    def _on_task_selection_changed(self, key: str, variable):
        self.task_selection[key] = bool(variable.get())
        self._refresh_dashboard_stats()
        if key == "mastering" and variable.get():
            self.after(100, self._open_mastering_settings)

    def _open_mastering_settings(self):
        """Open the detailed mastering dialog as soon as the feature is selected."""
        existing = self.mastering_dialog
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return
            except Exception:
                self.mastering_dialog = None

        dialog = ctk.CTkToplevel(self)
        self.mastering_dialog = dialog
        dialog.title("MusicRipper – Mastering-Einstellungen")
        dialog.geometry("860x880")
        dialog.minsize(700, 680)
        dialog.configure(fg_color=BG)
        dialog.transient(self)
        dialog.grab_set()
        dialog.grid_columnconfigure(0, weight=1)
        dialog.protocol("WM_DELETE_WINDOW", lambda: self._close_mastering_dialog(dialog))

        Label(dialog, text="MASTERING", text_color=TEXT,
                     font=ctk.CTkFont(size=24, weight="bold")).pack(anchor="w", padx=24, pady=(18, 3))
        Label(dialog,
                     text="Drei Wege, ein Ziel: ein guter Master ohne viel Aufwand. Das Original bleibt immer unverändert.",
                     text_color=MUTED, wraplength=760, justify="left").pack(anchor="w", padx=24, pady=(0, 10))

        body = ctk.CTkScrollableFrame(dialog, fg_color=BG, corner_radius=0)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 6))

        def card(title: str, subtitle: str | None = None, parent=None):
            panel = ctk.CTkFrame(parent if parent is not None else body, fg_color=PANEL, corner_radius=12,
                                 border_width=1, border_color=BORDER)
            panel.pack(fill="x", padx=8, pady=7)
            Label(panel, text=title, text_color=TEXT,
                         font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=15, pady=(12, 2))
            if subtitle:
                Label(panel, text=subtitle, text_color=MUTED, wraplength=730,
                             justify="left").pack(anchor="w", padx=15, pady=(0, 8))
            return panel

        # ------------------------------------------------------------------------------------
        # Neues Konzept: drei klare Wege statt Engine-Zoo. Alles Weitere ist nach Bedarf ein-/ausgeklappt.
        # ------------------------------------------------------------------------------------
        engine_names = {
            "sonicmaster": "SonicMaster",
            "damp_ml": "DAMP ML / Mastering5",
            "dsp": "DSP Mastering",
        }
        footer = ctk.CTkFrame(dialog, fg_color="transparent")
        footer.pack(fill="x", padx=20, pady=(4, 16))
        summary_label = Label(footer, text="", text_color=CYAN, anchor="w", wraplength=520, justify="left",
                              font=ctk.CTkFont(size=12, weight="bold"))
        summary_label.pack(side="left", fill="x", expand=True)
        way_var = ctk.StringVar(value="reference" if self.mastering_mode == "reference"
                                else ("ai" if self.mastering_engine in {"sonicmaster", "damp_ml"} else "auto"))
        ai_engine_var = ctk.StringVar(value=self.mastering_engine if self.mastering_engine in {"sonicmaster", "damp_ml"}
                                      else "sonicmaster")
        reference_state = {"path": self.mastering_reference_path}
        character_labels = [name for name, key in MASTERING_OPTIONS.items() if key != "reference"]
        current_character = next((name for name, key in MASTERING_OPTIONS.items()
                                  if key == self.mastering_mode and key != "reference"), character_labels[0])
        profile_var = ctk.StringVar(value=current_character)

        try:
            from core.sonicmaster_manager import sonicmaster_install_status
            sonic_ready = bool(sonicmaster_install_status().get("installed"))
        except Exception:
            sonic_ready = False
        try:
            from core.damp_manager import damp_install_status
            damp_ready = bool(damp_install_status().get("installed"))
        except Exception:
            damp_ready = False

        ways_card = card("Wie soll gemastert werden?",
                         "Wähle einen Weg. Alles läuft lokal auf deinem Rechner, das Original bleibt unverändert.")
        way_frames: dict[str, tuple] = {}

        def way_card(key: str, icon: str, title: str, description: str, badge: str, badge_color: str):
            frame = ctk.CTkFrame(ways_card, fg_color=PANEL_ALT, corner_radius=12, border_width=2, border_color=BORDER)
            frame.pack(fill="x", padx=15, pady=5)
            frame.grid_columnconfigure(1, weight=1)
            icon_label = Label(frame, text=icon, width=44, text_color=CYAN, font=ctk.CTkFont(size=26, weight="bold"))
            icon_label.grid(row=0, column=0, rowspan=2, padx=(10, 2), pady=10, sticky="n")
            title_label = Label(frame, text=title, anchor="w", text_color=TEXT, font=ctk.CTkFont(size=15, weight="bold"))
            title_label.grid(row=0, column=1, sticky="ew", padx=6, pady=(10, 0))
            badge_label = chip(frame, badge, color=badge_color, fill=PANEL)
            badge_label.grid(row=0, column=2, padx=(0, 12), pady=(10, 0), sticky="e")
            description_label = Label(frame, text=description, anchor="w", justify="left", wraplength=620, text_color=MUTED)
            description_label.grid(row=1, column=1, columnspan=2, sticky="ew", padx=6, pady=(0, 10))
            for widget in (frame, icon_label, title_label, badge_label, description_label):
                widget.bind("<Button-1>", lambda _event, k=key: choose_way(k))
            way_frames[key] = (frame, badge_label)

        way_card("auto", "✦", "Automatisch (empfohlen)",
                 "Transparentes Mastering mit klassischer Signalverarbeitung: gleichmäßige Lautheit, True-Peak-Schutz und behutsame Klangkorrektur. Funktioniert sofort, ohne Download.",
                 "SOFORT BEREIT", GREEN)
        way_card("reference", "⇄", "Wie ein Referenzsong",
                 "Dein Song soll klingen wie ein Song deiner Wahl: Klangbalance, Lautheit und Stereobreite werden angeglichen. Funktioniert sofort, ohne Download.",
                 "SOFORT BEREIT", GREEN)
        way_card("ai", "◈", "KI-Mastering (optional)",
                 "Neuronale bzw. KI-gestützte Verfahren (SonicMaster, DAMP). Brauchen eine einmalige Einrichtung und rechnen deutlich länger. Das Ergebnis kann den Klangcharakter stärker verändern.",
                 "EINRICHTUNG NÖTIG" if not (sonic_ready or damp_ready) else "BEREIT",
                 ORANGE if not (sonic_ready or damp_ready) else GREEN)

        # --- Detailbereich Referenz ---------------------------------------------------------
        reference_slot = ctk.CTkFrame(body, fg_color="transparent")
        reference_slot.pack(fill="x")
        reference_box = card("Referenzsong", "Wähle einen Song, dessen Klang dir gefällt (am besten ein fertig gemasterter Titel ähnlicher Musik).",
                             parent=reference_slot)
        ref_row = ctk.CTkFrame(reference_box, fg_color="transparent")
        ref_row.pack(fill="x", padx=15, pady=(0, 8))
        reference_label = Label(
            ref_row, anchor="w", justify="left", wraplength=470, text_color=MUTED,
            text=(f"Referenz: {Path(reference_state['path']).name}" if reference_state["path"] else "Referenz: keine gewählt"))
        reference_label.pack(side="left", padx=(0, 10))

        def choose_reference():
            chosen = filedialog.askopenfilename(
                parent=dialog, title="Referenzsong für den Klangabgleich wählen",
                filetypes=[("Audiodateien", " ".join(f"*{ext}" for ext in sorted(SUPPORTED))), ("Alle Dateien", "*.*")])
            if chosen:
                reference_state["path"] = chosen
                reference_label.configure(text=f"Referenz: {Path(chosen).name}", text_color=TEXT)
                refresh_summary()
        button(ref_row, "Referenzsong wählen …", choose_reference, kind="primary", height=34, size=12).pack(side="right")
        ref_loudness_var = ctk.BooleanVar(value=self.mastering_ref_match_loudness)
        ctk.CTkCheckBox(reference_box, text="Lautheit der Referenz übernehmen", variable=ref_loudness_var,
                        text_color=TEXT, fg_color=BLUE, hover_color=BLUE_HOVER).pack(anchor="w", padx=15, pady=(0, 4))
        ref_width_var = ctk.BooleanVar(value=self.mastering_ref_match_width)
        ctk.CTkCheckBox(reference_box, text="Stereobreite der Referenz übernehmen (nur bei Stereo-Quellen)", variable=ref_width_var,
                        text_color=TEXT, fg_color=BLUE, hover_color=BLUE_HOVER).pack(anchor="w", padx=15, pady=(0, 10))
        strength_line = ctk.CTkFrame(reference_box, fg_color="transparent")
        strength_line.pack(fill="x", padx=15, pady=(0, 3))
        Label(strength_line, text="Stärke des Klangabgleichs", text_color=TEXT,
              font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        strength_value = Label(strength_line, text=f"{self.mastering_intensity:.0%}", text_color=CYAN)
        strength_value.pack(side="right")
        ref_strength_slider = ctk.CTkSlider(reference_box, from_=0.1, to=1.0, number_of_steps=18,
                                            command=lambda v: strength_value.configure(text=f"{float(v):.0%}"))
        ref_strength_slider.set(self.mastering_intensity)
        ref_strength_slider.pack(fill="x", padx=15, pady=(0, 6))
        Label(reference_box, text="Der Klangabgleich korrigiert die Klangbalance sanft (max. ±3 dB pro Terzband). Bei 100 % wird die Referenz so nah wie möglich erreicht, ohne den Song zu verbiegen.",
              text_color=MUTED, wraplength=730, justify="left").pack(anchor="w", padx=15, pady=(0, 14))

        # --- Detailbereich KI ------------------------------------------------------------------
        ai_slot = ctk.CTkFrame(body, fg_color="transparent")
        ai_slot.pack(fill="x")
        ai_box = card("KI-Verfahren wählen",
                      "Nur sinnvoll, wenn du mehr Zeit mitbringst. Fehlende Komponenten werden erst nach deiner Bestätigung heruntergeladen.",
                      parent=ai_slot)
        ai_rows: dict[str, ctk.CTkFrame] = {}

        def ai_row(key: str, title: str, description: str, ready: bool, setup_command):
            frame = ctk.CTkFrame(ai_box, fg_color=PANEL_ALT, corner_radius=10, border_width=2, border_color=BORDER)
            frame.pack(fill="x", padx=15, pady=4)
            frame.grid_columnconfigure(0, weight=1)
            title_label = Label(frame, text=title, anchor="w", text_color=TEXT, font=ctk.CTkFont(size=14, weight="bold"))
            title_label.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 0))
            chip(frame, "BEREIT" if ready else "EINRICHTUNG NÖTIG", color=GREEN if ready else ORANGE,
                 fill=PANEL).grid(row=0, column=1, padx=(0, 10), pady=(8, 0))
            description_label = Label(frame, text=description, anchor="w", justify="left", wraplength=480, text_color=MUTED)
            description_label.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
            button(frame, "Einrichten / prüfen" if not ready else "Prüfen", setup_command, height=30, size=12,
                   width=150).grid(row=1, column=1, padx=(0, 10), pady=(0, 8))
            for widget in (frame, title_label, description_label):
                widget.bind("<Button-1>", lambda _event, k=key: choose_ai(k))
            ai_rows[key] = frame

        ai_row("sonicmaster", "SonicMaster", "Generatives Audiomodell. Kann den Klangcharakter verändern; läuft auf dieser Hardware auf der CPU.",
               sonic_ready, lambda: self._prompt_sonicmaster_setup(resume_pipeline=False))
        ai_row("damp_ml", "DAMP ML / Mastering5", "Sucht EQ-, Dynamik- und Limiter-Parameter und bewertet sie mit einem Qualitätsmodell. Nicht generativ, CPU-intensiv, AGPL-3.0.",
               damp_ready, lambda: self._prompt_damp_setup(resume_pipeline=False))
        Label(ai_box, text="Qualität (nur SonicMaster): Inferenz-Schritte", text_color=TEXT,
              font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=15, pady=(10, 4))
        steps_var = ctk.StringVar(value=str(self.mastering_ai_steps))
        ctk.CTkOptionMenu(ai_box, variable=steps_var, values=["10", "15", "20"], width=150).pack(anchor="w", padx=15, pady=(0, 4))
        Label(ai_box, text="20 = Qualitätsvorgabe · 10 = offizieller Standard · mehr Schritte dauern länger, garantieren aber keine bessere Klangqualität.",
              text_color=MUTED, wraplength=730, justify="left").pack(anchor="w", padx=15, pady=(0, 8))
        Label(ai_box, text="Zusätzliche KI-Anweisung (nur SonicMaster, optional)", text_color=TEXT,
              font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=15, pady=(0, 4))
        custom_prompt_box = ctk.CTkTextbox(ai_box, height=60, wrap="word")
        custom_prompt_box.pack(fill="x", padx=15, pady=(0, 10))
        if self.mastering_ai_custom_prompt:
            custom_prompt_box.insert("1.0", self.mastering_ai_custom_prompt)
        quality_guard_var = ctk.BooleanVar(value=self.mastering_quality_guard)
        ctk.CTkCheckBox(ai_box, text="Klangtreue-Schutz: KI-Ergebnisse mit starker Abweichung vom Original verwerfen",
                        variable=quality_guard_var, text_color=TEXT, fg_color=BLUE,
                        hover_color=BLUE_HOVER).pack(anchor="w", padx=15, pady=(0, 6))
        keep_candidate_var = ctk.BooleanVar(value=self.mastering_keep_ai_candidate)
        ctk.CTkCheckBox(ai_box, text="Abgelehnten KI-Kandidaten zum Hörvergleich zusätzlich speichern (mehr Speicherplatz)",
                        variable=keep_candidate_var, text_color=TEXT, fg_color=BLUE,
                        hover_color=BLUE_HOVER).pack(anchor="w", padx=15, pady=(0, 6))
        Label(ai_box, text="Der Klangtreue-Schutz vergleicht Frequenzbalance, Stereo-Korrelation, Dynamik und Songdauer mit dem Original. Bei starken Abweichungen wird statt eines schlechteren KI-Ergebnisses ein transparenter Master aus der Quelle erstellt.",
              text_color=MUTED, wraplength=730, justify="left").pack(anchor="w", padx=15, pady=(0, 14))

        # --- Klangcharakter (Automatisch + KI) --------------------------------------------------
        character_slot = ctk.CTkFrame(body, fg_color="transparent")
        character_slot.pack(fill="x")
        character_box = card("Klangcharakter", "Ein Startpunkt für den Gesamtklang. Feinjustierung ist unter „Erweitert“ möglich.",
                             parent=character_slot)
        ctk.CTkOptionMenu(character_box, variable=profile_var, values=character_labels, width=480, height=40,
                          command=lambda _value: refresh_summary()).pack(anchor="w", padx=15, pady=(0, 10))
        intensity_row = ctk.CTkFrame(character_box, fg_color="transparent")
        intensity_row.pack(fill="x", padx=15, pady=(2, 3))
        Label(intensity_row, text="Intensität", text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        intensity_value = Label(intensity_row, text=f"{self.mastering_intensity:.0%}", text_color=CYAN)
        intensity_value.pack(side="right")
        intensity_slider = ctk.CTkSlider(character_box, from_=0.1, to=1.0, number_of_steps=18,
                                         command=lambda v: intensity_value.configure(text=f"{float(v):.0%}"))
        intensity_slider.set(self.mastering_intensity)
        intensity_slider.pack(fill="x", padx=15, pady=(0, 14))

        # --- Lautheit & Export (immer sichtbar) --------------------------------------------------
        loud_card = card("Lautheit und Export", "Wie laut soll das Ergebnis werden? „Streaming“ passt für die meisten Plattformen.")
        lufs_presets = {"Dynamisch (−16)": -16.0, "Streaming (−14)": -14.0, "Laut (−11)": -11.0}
        lufs_row = ctk.CTkFrame(loud_card, fg_color="transparent")
        lufs_row.pack(fill="x", padx=15, pady=(0, 3))
        Label(lufs_row, text="Ziel-Lautheit", text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        lufs_value = Label(lufs_row, text=f"{self.mastering_target_lufs:.1f} LUFS", text_color=CYAN)
        lufs_value.pack(side="right")
        lufs_slider = ctk.CTkSlider(loud_card, from_=-20, to=-9, number_of_steps=22)

        def on_lufs_slider(value):
            lufs_value.configure(text=f"{float(value):.1f} LUFS")
            lufs_segments.set(next((label for label, v in lufs_presets.items() if abs(v - float(value)) < 0.26), ""))
            refresh_summary()

        def on_lufs_preset(label):
            lufs_slider.set(lufs_presets[label])
            on_lufs_slider(lufs_presets[label])
        lufs_segments = ctk.CTkSegmentedButton(loud_card, values=list(lufs_presets), command=on_lufs_preset,
                                               fg_color=PANEL_ALT, selected_color=BLUE, selected_hover_color=BLUE_HOVER,
                                               unselected_color=PANEL_ALT, unselected_hover_color=PANEL_HOVER)
        lufs_segments.pack(anchor="w", padx=15, pady=(2, 8))
        lufs_slider.configure(command=on_lufs_slider)
        lufs_slider.set(self.mastering_target_lufs)
        lufs_slider.pack(fill="x", padx=15, pady=(0, 4))
        lufs_segments.set(next((label for label, v in lufs_presets.items() if abs(v - self.mastering_target_lufs) < 0.26), ""))
        Label(loud_card, text="Beim Referenz-Mastering mit „Lautheit der Referenz übernehmen“ wird dieser Wert durch die Lautheit der Referenz ersetzt.",
              text_color=MUTED, wraplength=730, justify="left").pack(anchor="w", padx=15, pady=(0, 8))
        bitrate_var = ctk.StringVar(value=self.mastering_mp3_bitrate)
        export_row = ctk.CTkFrame(loud_card, fg_color="transparent")
        export_row.pack(fill="x", padx=15, pady=(0, 14))
        Label(export_row, text="MP3-Bitrate der vollständigen Masterdatei", text_color=TEXT).pack(side="left")
        ctk.CTkOptionMenu(export_row, variable=bitrate_var, values=["320k", "256k", "192k"], width=130).pack(side="right")

        # --- Erweitert (eingeklappt) --------------------------------------------------------------
        advanced_state = {"open": False}
        advanced_toggle = button(body, "▸  Erweitert: EQ, Dynamik, Stereo, True-Peak", None, kind="ghost", height=36, size=13)
        advanced_toggle.pack(anchor="w", padx=14, pady=(6, 0))
        advanced_slot = ctk.CTkFrame(body, fg_color="transparent")
        advanced_slot.pack(fill="x")
        advanced_box = card("Erweiterte Klang-Einstellungen",
                            "Für Feinarbeit. Kleine Korrekturen von etwa 0,5–1,5 dB sind beim Mastering meist sinnvoller als starke Eingriffe.",
                            parent=advanced_slot)
        row = ctk.CTkFrame(advanced_box, fg_color="transparent")
        row.pack(fill="x", padx=15, pady=(0, 10))
        Label(row, text="True-Peak-Grenze", text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        true_peak_var = ctk.StringVar(value=f"{self.mastering_true_peak_db:.1f} dBTP")
        ctk.CTkOptionMenu(row, variable=true_peak_var, values=["-2.0 dBTP", "-1.5 dBTP", "-1.0 dBTP", "-0.5 dBTP"],
                          width=150).pack(side="right")
        Label(advanced_box, text="Dynamikbearbeitung", text_color=TEXT,
              font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=15, pady=(0, 4))
        dynamics_labels = {"preserve": "Dynamik erhalten (kein Kompressor)",
                           "light": "Leichte Parallel-Kompression",
                           "medium": "Mittlere Parallel-Kompression"}
        dynamics_var = ctk.StringVar(value=dynamics_labels.get(self.mastering_dynamics_mode, dynamics_labels["preserve"]))
        ctk.CTkOptionMenu(advanced_box, variable=dynamics_var, values=list(dynamics_labels.values()),
                          width=430).pack(anchor="w", padx=15, pady=(0, 12))
        eq_sliders = {}

        def add_eq_slider(parent, key: str, label: str, value: float):
            line = ctk.CTkFrame(parent, fg_color="transparent")
            line.pack(fill="x", padx=15, pady=(3, 0))
            Label(line, text=label, text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
            readout = Label(line, text=f"{value:+.1f} dB", text_color=CYAN)
            readout.pack(side="right")
            slider = ctk.CTkSlider(parent, from_=-3.0, to=3.0, number_of_steps=60,
                                   command=lambda v, label=readout: label.configure(text=f"{float(v):+.1f} dB"))
            slider.set(value)
            slider.pack(fill="x", padx=15, pady=(0, 8))
            eq_sliders[key] = slider
        add_eq_slider(advanced_box, "bass", "Bass / Tiefen", self.mastering_bass_db)
        add_eq_slider(advanced_box, "low_mid", "Low-Mids / Wärme und Körper", self.mastering_low_mid_db)
        add_eq_slider(advanced_box, "presence", "Präsenz / Verständlichkeit", self.mastering_presence_db)
        add_eq_slider(advanced_box, "air", "Höhen / Air und Brillanz", self.mastering_air_db)
        width_line = ctk.CTkFrame(advanced_box, fg_color="transparent")
        width_line.pack(fill="x", padx=15, pady=(6, 3))
        Label(width_line, text="Stereo-Breite", text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        width_value = Label(width_line, text=f"{self.mastering_stereo_width:.2f}x", text_color=CYAN)
        width_value.pack(side="right")
        width_slider = ctk.CTkSlider(advanced_box, from_=0.8, to=1.2, number_of_steps=40,
                                     command=lambda v: width_value.configure(text=f"{float(v):.2f}x"))
        width_slider.set(self.mastering_stereo_width)
        width_slider.pack(fill="x", padx=15, pady=(0, 6))
        Label(advanced_box, text="Stereo-Verbreiterung kann die Mono-Kompatibilität verschlechtern. Bitte im Vorher/Nachher-Vergleich prüfen.",
              text_color=MUTED, wraplength=730, justify="left").pack(anchor="w", padx=15, pady=(0, 8))
        auto_eq_var = ctk.BooleanVar(value=self.mastering_auto_eq)
        ctk.CTkCheckBox(advanced_box, text="Zurückhaltende automatische EQ-Korrektur (nur Automatisch)", variable=auto_eq_var,
                        text_color=TEXT, fg_color=BLUE, hover_color=BLUE_HOVER).pack(anchor="w", padx=15, pady=(0, 6))
        low_cut_var = ctk.BooleanVar(value=self.mastering_low_cut)
        ctk.CTkCheckBox(advanced_box, text="Subsonischen Hochpass bei 24 Hz aktivieren", variable=low_cut_var,
                        text_color=TEXT, fg_color=BLUE, hover_color=BLUE_HOVER).pack(anchor="w", padx=15, pady=(0, 14))

        # --- Logik der Ansicht ---------------------------------------------------------------------
        def refresh_summary():
            way = way_var.get()
            if way == "reference":
                name = Path(reference_state["path"]).name if reference_state["path"] else "keine Referenz gewählt"
                text = f"Referenz-Mastering · {name}"
            elif way == "ai":
                text = f"KI-Mastering · {engine_names.get(ai_engine_var.get(), ai_engine_var.get())} · {profile_var.get()}"
            else:
                text = f"Automatisch · {profile_var.get()} · Ziel {float(lufs_slider.get()):.1f} LUFS"
            summary_label.configure(text=text)

        def refresh_way():
            way = way_var.get()
            for key, (frame, _badge) in way_frames.items():
                frame.configure(border_color=CYAN if key == way else BORDER,
                                fg_color=SELECTED_CARD if key == way else PANEL_ALT)
            for slot, show in ((reference_slot, way == "reference"), (ai_slot, way == "ai"),
                               (character_slot, way in {"auto", "ai"})):
                children = list(slot.winfo_children())
                for child in children:
                    if show:
                        child.pack(fill="x", padx=8, pady=7)
                    else:
                        child.pack_forget()
            for key, frame in ai_rows.items():
                frame.configure(border_color=CYAN if key == ai_engine_var.get() else BORDER,
                                fg_color=SELECTED_CARD if key == ai_engine_var.get() else PANEL_ALT)
            refresh_summary()

        def choose_way(key: str):
            way_var.set(key)
            refresh_way()

        def choose_ai(key: str):
            ai_engine_var.set(key)
            way_var.set("ai")
            refresh_way()

        def toggle_advanced():
            advanced_state["open"] = not advanced_state["open"]
            for child in advanced_slot.winfo_children():
                if advanced_state["open"]:
                    child.pack(fill="x", padx=8, pady=7)
                else:
                    child.pack_forget()
            advanced_toggle.configure(text=("▾" if advanced_state["open"] else "▸") +
                                      "  Erweitert: EQ, Dynamik, Stereo, True-Peak")
        advanced_toggle.configure(command=toggle_advanced)
        for child in advanced_slot.winfo_children():
            child.pack_forget()
        refresh_way()


        def apply_settings():
            way = way_var.get()
            self.mastering_reference_path = reference_state["path"]
            if way == "reference":
                if not self.mastering_reference_path or not Path(self.mastering_reference_path).is_file():
                    messagebox.showwarning("Referenz fehlt", "Bitte wähle eine vorhandene Referenzdatei oder einen anderen Weg.", parent=dialog)
                    return
                self.mastering_engine = "dsp"
                self.mastering_mode = "reference"
                self.mastering_intensity = float(ref_strength_slider.get())
            elif way == "ai":
                self.mastering_engine = ai_engine_var.get() if ai_engine_var.get() in {"sonicmaster", "damp_ml"} else "sonicmaster"
                self.mastering_mode = MASTERING_OPTIONS.get(profile_var.get(), "auto")
                self.mastering_intensity = float(intensity_slider.get())
            else:
                self.mastering_engine = "dsp"
                self.mastering_mode = MASTERING_OPTIONS.get(profile_var.get(), "auto")
                self.mastering_intensity = float(intensity_slider.get())
            self.mastering_ref_match_loudness = bool(ref_loudness_var.get())
            self.mastering_ref_match_width = bool(ref_width_var.get())
            self.mastering_ai_steps = int(steps_var.get())
            self.mastering_ai_custom_prompt = custom_prompt_box.get("1.0", "end").strip()[:700]
            self.mastering_quality_guard = bool(quality_guard_var.get())
            self.mastering_keep_ai_candidate = bool(keep_candidate_var.get())
            self.mastering_target_lufs = round(float(lufs_slider.get()), 1)
            self.mastering_true_peak_db = float(true_peak_var.get().split()[0])
            self.mastering_dynamics_mode = next((key for key, value in dynamics_labels.items()
                                                  if value == dynamics_var.get()), "preserve")
            self.mastering_bass_db = float(eq_sliders["bass"].get())
            self.mastering_low_mid_db = float(eq_sliders["low_mid"].get())
            self.mastering_presence_db = float(eq_sliders["presence"].get())
            self.mastering_air_db = float(eq_sliders["air"].get())
            self.mastering_stereo_width = float(width_slider.get())
            self.mastering_auto_eq = bool(auto_eq_var.get())
            self.mastering_low_cut = bool(low_cut_var.get())
            self.mastering_mp3_bitrate = bitrate_var.get()
            self._save_mastering_settings()
            self._set_status(f"Mastering gespeichert · {summary_label.cget('text')} · MP3 {self.mastering_mp3_bitrate}")
            self._close_mastering_dialog(dialog)
        button(footer, "Abbrechen", lambda: self._close_mastering_dialog(dialog), width=110).pack(side="right", padx=(8, 0))
        button(footer, "Übernehmen", apply_settings, kind="primary", width=140).pack(side="right")

    def _close_mastering_dialog(self, dialog):
        try:
            if dialog.winfo_exists():
                dialog.grab_release()
                dialog.destroy()
        except Exception:
            pass
        if self.mastering_dialog is dialog:
            self.mastering_dialog = None

    def _on_stem_engine_change(self, value: str):
        self.stem_engine = value
        self._save_mastering_settings()

    def _on_stem_model_change(self, value: str):
        if value != "htdemucs_6s" and any(
            name in getattr(self, "stem_custom_outputs", []) for name in ("guitar", "piano")
        ) and getattr(self, "stem_output_mode", "all_stems") == "custom":
            value = "htdemucs_6s"
            if hasattr(self, "stem_model_var"):
                self.stem_model_var.set(value)
            messagebox.showinfo(
                "HT-Demucs 6s erforderlich",
                "Deine eigene Stem-Auswahl enthält Gitarre oder Klavier. Dafür wird HT-Demucs 6s benötigt; das Modell wurde entsprechend ausgewählt.",
            )
        self.stem_model_name = value
        self._save_mastering_settings()
        self._set_status(f"Demucs-Modell gespeichert: {value}")
        self._update_stem_output_help()

    def _update_stem_output_help(self):
        if not hasattr(self, "stem_output_help") or not self.stem_output_help.winfo_exists():
            return
        descriptions = {
            "instrumental": "Es wird nur ein Instrumental-Mix ohne Gesang ausgegeben. Die übrigen Quellspuren werden nicht als einzelne Dateien gespeichert.",
            "vocals": "Es wird nur die isolierte Gesangsspur ausgegeben.",
            "vocals_instrumental": "Es werden zwei Dateien gespeichert: isolierter Gesang und Instrumental-Mix.",
            "all_stems": "Es werden alle Quellspuren des gewählten Modells gespeichert: vier Spuren bei FT/Standard oder sechs Spuren bei 6s.",
            "custom": "Wähle unten exakt die Dateien aus, die MusicRipper speichern soll.",
        }
        if self.stem_model_name != "htdemucs_6s" and self.stem_output_mode == "all_stems":
            descriptions["all_stems"] += " Gitarre und Klavier sind nur im 6-Stem-Modell verfügbar."
        self.stem_output_help.configure(text=descriptions.get(self.stem_output_mode, ""))

    def _on_stem_output_mode_change(self, mode: str, label: str | None = None):
        self.stem_output_mode = mode
        if hasattr(self, "stem_custom_frame"):
            if mode == "custom":
                if not self.stem_custom_frame.winfo_manager():
                    self.stem_custom_frame.pack(fill="x", padx=18, pady=(0, 12))
            else:
                self.stem_custom_frame.pack_forget()
        self._update_stem_output_help()
        self._save_mastering_settings()
        self._set_status(f"Stem-Ausgabe gewählt: {label or mode}")

    def _on_stem_custom_output_change(self, item: str, variable):
        selected = [key for key, var in self.stem_custom_vars.items() if var.get()]
        if not selected:
            variable.set(True)
            messagebox.showwarning("Stem-Auswahl", "Bitte mindestens eine Ausgabe ausgewählt lassen.")
            return
        if any(name in selected for name in ("guitar", "piano")) and self.stem_model_name != "htdemucs_6s":
            self.stem_model_name = "htdemucs_6s"
            if hasattr(self, "stem_model_var"):
                self.stem_model_var.set(self.stem_model_name)
            messagebox.showinfo("Trennmodell angepasst", "Gitarre und Klavier benötigen HT-Demucs 6s. Dieses Modell wurde automatisch ausgewählt.")
        self.stem_custom_outputs = selected
        self._update_stem_output_help()
        self._save_mastering_settings()

    def _current_stem_outputs(self, model_name: str | None = None, *, for_midi: bool = False) -> tuple[str, ...]:
        from core.stem_selection import resolve_stem_outputs
        selected_model = model_name or self.stem_model_name
        if for_midi and selected_model == "htdemucs_6s":
            return resolve_stem_outputs("all_stems", model_name=selected_model)
        return resolve_stem_outputs(self.stem_output_mode, self.stem_custom_outputs, selected_model)

    def _on_demucs_provider_change(self, mode: str, label: str):
        self.demucs_provider_mode = mode
        self.gpu_policy = {"cpu": "cpu", "directml": "directml"}.get(mode, "auto")
        self._save_mastering_settings()
        self._set_status(f"Demucs-Rechenmodus gespeichert: {label}")

    def _on_score_model_change(self, label: str):
        self.score_model = SCORE_MODEL_OPTIONS.get(label, "muscriptor_medium")
        self._save_mastering_settings()
        self._set_status(f"Partiturmodell gewählt: {label}")

    def _read_cached_huggingface_token(self) -> str | None:
        """Read an existing local HF token without copying it into app settings."""
        for variable in ("HF_TOKEN", "HUGGINGFACE_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACEHUB_API_TOKEN"):
            value = os.environ.get(variable, "").strip()
            if value.startswith("hf_"):
                return value

        candidates: list[Path] = []
        explicit_token_path = os.environ.get("HF_TOKEN_PATH")
        if explicit_token_path:
            candidates.append(Path(explicit_token_path).expanduser())
        for home in (
            Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")),
            Path.home() / ".cache" / "huggingface",
            Path.home() / ".huggingface",
        ):
            candidates.append(home / "token")
        seen: set[str] = set()
        for token_file in candidates:
            try:
                key = str(token_file.resolve()).casefold()
                if key in seen:
                    continue
                seen.add(key)
                if token_file.is_file():
                    value = token_file.read_text(encoding="utf-8").strip()
                    if value.startswith("hf_"):
                        return value
            except OSError:
                continue
        return None

    def _cached_huggingface_token(self) -> bool:
        return self._read_cached_huggingface_token() is not None

    def _open_local_model_folder(self):
        """Open the configured central model directory in Windows Explorer."""
        from core.model_paths import user_models_root
        folder = user_models_root().expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(str(folder))
            else:
                webbrowser.open(folder.as_uri())
        except Exception as exc:
            messagebox.showerror("Modellordner konnte nicht geöffnet werden", str(exc), parent=self)

    def _open_local_model_import_dialog(self, only: str | None = None):
        """Register already-downloaded model folders without copying large files."""
        from core.model_paths import get_registered_model_path
        from core.model_manager import user_model_root
        from core.local_model_import import (
            discover_local_model_locations, register_muscriptor_weights,
            register_sonicmaster_checkpoint, register_sonicmaster_t5,
            register_sonicmaster_vae,
        )

        dialog = ctk.CTkToplevel(self)
        dialog.title("MusicRipper – vorhandene lokale KI-Modelle einbinden")
        dialog.geometry("790x650")
        dialog.minsize(700, 560)
        dialog.resizable(True, True)
        dialog.configure(fg_color=BG)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        Label(
            dialog, text="VORHANDENE KI-MODELLE EINBINDEN", text_color=TEXT,
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(anchor="w", padx=24, pady=(22, 6))
        Label(
            dialog,
            text=("MusicRipper sucht zuerst in seinen Modellordnern und im üblichen Hugging-Face-Cache. "
                  "Du kannst zusätzlich bereits vorhandene Modellordner oder Gewichtsdateien auswählen. "
                  "Die Dateien werden nur registriert – nicht noch einmal kopiert. Das spart mehrere GB Speicherplatz.\n\n"
                  "Importiere nur Modelle, für die du die jeweiligen Lizenz- und Zugangsbedingungen erfüllen darfst."),
            text_color=MUTED, wraplength=730, justify="left",
        ).pack(anchor="w", padx=24, pady=(0, 14))

        status_var = ctk.StringVar(value="Bereit. Wähle ein Modell oder starte die automatische Suche.")
        status_label = Label(dialog, textvariable=status_var, text_color=CYAN,
                                    wraplength=730, justify="left")
        status_label.pack(fill="x", padx=24, pady=(0, 10))

        cards = ctk.CTkFrame(dialog, fg_color="transparent")
        cards.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        cards.grid_columnconfigure(0, weight=1)

        definitions = []
        if only in (None, "sonic"):
            definitions.extend([
                ("SonicMaster-Checkpoint", "Datei model.safetensors auswählen · SHA-256 wird geprüft", "file",
                 register_sonicmaster_checkpoint, "SonicMaster-Checkpoint auswählen"),
                ("FLAN-T5-Large", "Modellordner mit config.json, Tokenizer und Gewichten auswählen", "dir",
                 register_sonicmaster_t5, "FLAN-T5-Ordner auswählen"),
                ("Stable-Audio-VAE", "Repository-Ordner mit vae/config.json und VAE-Gewichten auswählen", "dir",
                 register_sonicmaster_vae, "Stable-Audio-VAE-Ordner auswählen"),
            ])
        if only in (None, "partitur"):
            definitions.append(("MuScriptor Medium", "Modellordner oder einzelne model.safetensors-Datei auswählen", "file_or_dir",
                                register_muscriptor_weights, "MuScriptor-Modellordner auswählen"))

        def run_registration(label_text, func, source_path):
            status_var.set(f"Prüfe und registriere {label_text} …")
            def worker():
                try:
                    if func is register_muscriptor_weights:
                        result = func(source_path, user_model_root(), model_size="medium")
                    else:
                        result = func(source_path, user_model_root())
                    message = f"{label_text} eingebunden (ohne Kopie):\n{result}"
                    success = True
                except Exception as exc:
                    message = f"{label_text} konnte nicht eingebunden werden:\n{type(exc).__name__}: {exc}"
                    success = False
                def finish():
                    if not dialog.winfo_exists():
                        return
                    status_var.set(message)
                    status_label.configure(text_color=GREEN if success else ORANGE)
                try:
                    self.after(0, finish)
                except Exception:
                    pass
            threading.Thread(target=worker, name="MusicRipper-Model-Import", daemon=True).start()

        for row_index, (title, detail, kind, func, button_label) in enumerate(definitions):
            card = ctk.CTkFrame(cards, fg_color=PANEL, corner_radius=10)
            card.grid(row=row_index, column=0, sticky="ew", padx=4, pady=5)
            card.grid_columnconfigure(0, weight=1)
            Label(card, text=title, text_color=TEXT,
                         font=ctk.CTkFont(size=14, weight="bold")).grid(
                             row=0, column=0, sticky="w", padx=14, pady=(10, 2))
            Label(card, text=detail, text_color=MUTED, wraplength=470,
                         justify="left").grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
            def choose(kind=kind, func=func, title=title, button_label=button_label, pick_file=False):
                if kind == "file" or pick_file:
                    source_path = filedialog.askopenfilename(
                        parent=dialog, title=button_label,
                        filetypes=[("Safetensors-Modell", "*.safetensors"), ("Alle Dateien", "*.*")],
                    )
                else:
                    source_path = filedialog.askdirectory(parent=dialog, title=button_label, mustexist=True)
                if source_path:
                    run_registration(title, func, source_path)
            if kind == "file_or_dir":
                picker = ctk.CTkFrame(card, fg_color="transparent")
                picker.grid(row=0, column=1, rowspan=2, padx=12, pady=8)
                ctk.CTkButton(picker, text="Ordner auswählen", width=180, fg_color=PANEL_ALT,
                              command=lambda: choose()).pack(pady=(0, 5))
                ctk.CTkButton(picker, text="model.safetensors auswählen", width=180, fg_color=PANEL_ALT,
                              command=lambda: choose(pick_file=True)).pack()
            else:
                ctk.CTkButton(card, text=button_label, width=245, fg_color=PANEL_ALT,
                              command=choose).grid(row=0, column=1, rowspan=2, padx=12, pady=10)

        footer = ctk.CTkFrame(dialog, fg_color="transparent")
        footer.pack(fill="x", padx=20, pady=(0, 18))
        def auto_discover():
            status_var.set("Durchsuche lokale MusicRipper- und Hugging-Face-Modellordner …")
            status_label.configure(text_color=CYAN)
            def worker():
                try:
                    from core.model_paths import register_model_path
                    found = discover_local_model_locations(user_model_root())
                    if only == "sonic":
                        found = {k: v for k, v in found.items() if k.startswith("sonicmaster_")}
                    elif only == "partitur":
                        found = {k: v for k, v in found.items() if k.startswith("muscriptor_")}
                    for key, path in found.items():
                        register_model_path(key, path, user_model_root())
                    if found:
                        message = "Gefundene Modelle wurden ohne Kopieren eingebunden:\n" + "\n".join(
                            f"• {key}: {path}" for key, path in found.items()
                        )
                        success = True
                    else:
                        message = ("Keine vollständigen passenden Modellgewichte gefunden. "
                                   "Wähle den Ordner bzw. die Datei manuell aus.")
                        success = False
                except Exception as exc:
                    message = f"Automatische Suche fehlgeschlagen: {type(exc).__name__}: {exc}"
                    success = False
                def finish():
                    if dialog.winfo_exists():
                        status_var.set(message)
                        status_label.configure(text_color=GREEN if success else ORANGE)
                try:
                    self.after(0, finish)
                except Exception:
                    pass
            threading.Thread(target=worker, name="MusicRipper-Model-Discovery", daemon=True).start()
        ctk.CTkButton(footer, text="Automatisch lokale Modelle suchen", fg_color=BLUE,
                      command=auto_discover).pack(side="left")
        ctk.CTkButton(footer, text="Modellordner öffnen", fg_color=PANEL_ALT,
                      command=self._open_local_model_folder).pack(side="left", padx=(8, 0))
        ctk.CTkButton(footer, text="Schließen", fg_color=PANEL_ALT,
                      command=dialog.destroy).pack(side="right")
        return dialog

    def _prompt_sonicmaster_setup(self, *, resume_pipeline: bool = False):
        """Offer one-time installation of all local SonicMaster components."""
        if self.sonicmaster_setup_busy:
            return
        from core.sonicmaster_manager import sonicmaster_install_status
        status = sonicmaster_install_status()
        if status["installed"]:
            if resume_pipeline:
                self.after(100, self.start_pipeline)
            return
        free_gb = shutil.disk_usage(status["paths"].root.parent).free / (1024 ** 3)
        answer = messagebox.askyesno(
            "KI-Mastering einmalig lokal einrichten?",
            "Für das neuronale KI-Mastering fehlen noch lokale Komponenten.\n\n"
            f"Modellgewichte zusammen: ungefähr {status['model_assets_gb']:.1f} GB\n"
            "Zusätzlich: separate Python-Laufzeit und mehrere KI-Bibliotheken.\n"
            f"Empfohlener freier Festplattenspeicher: {status['recommended_free_disk_gb']:.0f} GB\n"
            f"Derzeit auf dem Modelllaufwerk frei: {free_gb:.1f} GB\n\n"
            "Der Download erfolgt nur nach deiner Zustimmung. Danach verarbeitet MusicRipper Musik vollständig lokal und offline.\n"
            "Deine Songs werden nicht hochgeladen. SonicMaster nutzt auf der Radeon 780M zunächst CPU-Verarbeitung.\n\n"
            "Möchtest du die Einrichtung starten?",
        )
        if answer:
            self._open_sonicmaster_access_dialog(resume_pipeline=resume_pipeline, free_gb=free_gb)
        else:
            self._set_status("SonicMaster nicht eingerichtet. DSP-Mastering und alle übrigen Funktionen bleiben verfügbar.")

    def _open_sonicmaster_access_dialog(self, *, resume_pipeline: bool, free_gb: float):
        dialog = ctk.CTkToplevel(self)
        self.sonicmaster_setup_window = dialog
        dialog.title("MusicRipper – SonicMaster-Zugang")
        dialog.geometry("820x690")
        dialog.minsize(740, 620)
        dialog.resizable(True, True)
        dialog.configure(fg_color=BG)
        # Keep this as a normal top-level window (not a transient modal). This
        # preserves Windows' own minimize button and lets the user switch apps.
        dialog.grid_columnconfigure(0, weight=1)

        Label(dialog, text="EINMALIGE LOKALE KI-EINRICHTUNG", text_color=TEXT,
                     font=ctk.CTkFont(size=23, weight="bold")).pack(anchor="w", padx=24, pady=(22, 8))
        Label(
            dialog,
            text=("SonicMaster und FLAN-T5-Large werden lokal gespeichert. Zusätzlich benötigt das Modell "
                  "den Stable-Audio-VAE. Für dessen Dateien gelten die Stability-AI-Community-Lizenzbedingungen; "
                  "diese musst du persönlich auf der Modellseite akzeptieren."),
            text_color=MUTED, wraplength=740, justify="left"
        ).pack(anchor="w", padx=24, pady=(0, 12))

        links = ctk.CTkFrame(dialog, fg_color="transparent")
        links.pack(fill="x", padx=20, pady=(0, 10))
        ctk.CTkButton(
            links, text="Stable-Audio-Zugriff / Lizenz öffnen", fg_color=PANEL_ALT,
            command=lambda: webbrowser.open("https://huggingface.co/stabilityai/stable-audio-open-1.0"),
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            links, text="Hugging-Face-Read-Token erstellen", fg_color=PANEL_ALT,
            command=lambda: webbrowser.open(HF_TOKEN_URL),
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            links, text="Vorhandene lokale Modelle einbinden", fg_color=PANEL_ALT,
            command=lambda: self._open_local_model_import_dialog("sonic"),
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            links, text="Modellordner öffnen", fg_color=PANEL_ALT,
            command=self._open_local_model_folder,
        ).pack(side="left", padx=4)

        from core.sonicmaster_manager import sonicmaster_install_status
        sonic_status = sonicmaster_install_status()
        vae_already_ready = sonic_status.get("vae_ready", False)
        cached_token = self._read_cached_huggingface_token() or ""
        token_var = ctk.StringVar(value=cached_token)
        token_entry = None
        if not vae_already_ready:
            Label(
                dialog, text="Hugging-Face-Read-Token – hier einfügen (nur für den einmaligen Download)",
                text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold")
            ).pack(anchor="w", padx=24, pady=(10, 4))
            Label(
                dialog,
                text=("Ein lokaler Token wurde gefunden. Du kannst ihn verwenden oder ersetzen."
                      if cached_token else
                      "Für den noch fehlenden Stable-Audio-VAE wird ein Hugging-Face-Read-Token benötigt. "
                      "Füge ihn mit der Schaltfläche 'Einfügen' ein."),
                text_color=GREEN if cached_token else TEXT, wraplength=740, justify="left",
            ).pack(anchor="w", padx=24, pady=(6, 6))
            token_row = ctk.CTkFrame(dialog, fg_color="transparent")
            token_row.pack(fill="x", padx=24, pady=(0, 8))
            token_entry = ctk.CTkEntry(
                token_row, textvariable=token_var, show="•", height=42,
                placeholder_text="hf_… – Read-Token hier einfügen oder eingeben",
            )
            token_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

            def paste_token_from_clipboard():
                try:
                    clipboard_value = dialog.clipboard_get().strip()
                except Exception:
                    clipboard_value = ""
                if not clipboard_value:
                    messagebox.showwarning(
                        "Zwischenablage leer", "In der Zwischenablage wurde kein Text gefunden.", parent=dialog
                    )
                    return
                token_var.set(clipboard_value)
                token_entry.focus_set()
                self._set_status("Hugging-Face-Token eingefügt. Er wird nicht in den App-Einstellungen gespeichert.")

            def toggle_token_visibility():
                currently_hidden = bool(token_entry.cget("show"))
                token_entry.configure(show="" if currently_hidden else "•")
                visibility_button.configure(text="Verbergen" if currently_hidden else "Anzeigen")

            ctk.CTkButton(
                token_row, text="Einfügen", width=100, fg_color=PANEL_ALT,
                command=paste_token_from_clipboard,
            ).pack(side="left", padx=(0, 8))
            visibility_button = ctk.CTkButton(
                token_row, text="Anzeigen", width=96, fg_color=PANEL_ALT,
                command=toggle_token_visibility,
            )
            visibility_button.pack(side="left")
        else:
            Label(
                dialog,
                text="Der Stable-Audio-VAE ist bereits lokal vorhanden. Für die noch fehlende Laufzeitinstallation "
                     "wird kein Hugging-Face-Token benötigt.",
                text_color=GREEN, wraplength=740, justify="left",
            ).pack(anchor="w", padx=24, pady=(8, 18))

        accepted = ctk.BooleanVar(value=vae_already_ready)
        if not vae_already_ready:
            Label(
                dialog,
                text="Bitte bestätige nach dem Lesen der Lizenzseite, dass du die Bedingungen akzeptierst:",
                text_color=TEXT, wraplength=740, justify="left",
            ).pack(anchor="w", padx=24, pady=(0, 5))
            ctk.CTkCheckBox(
                dialog,
                text="Ich habe die Lizenzbedingungen gelesen und akzeptiert.",
                variable=accepted, text_color=TEXT,
            ).pack(anchor="w", padx=24, pady=(0, 12))

        Label(
            dialog,
            text=(f"Freier Speicher: {free_gb:.1f} GB · Empfehlung: mindestens 14 GB. "
                  "Die Modellgewichte belegen zusammen ungefähr 7,2 GB; Laufzeit und Bibliotheken kommen hinzu."),
            text_color=ORANGE if free_gb < 14 else MUTED, wraplength=740, justify="left",
        ).pack(anchor="w", padx=24, pady=(0, 16))

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(fill="x", padx=20, pady=(0, 20))

        def close_dialog():
            try:
                if dialog.winfo_exists():
                    dialog.destroy()
            except Exception:
                pass
            self.sonicmaster_setup_window = None

        def minimize_dialog():
            try:
                dialog.iconify()
            except Exception:
                pass

        dialog.protocol("WM_DELETE_WINDOW", close_dialog)

        def begin_setup():
            token = (token_var.get().strip() if token_entry is not None else "") or self._read_cached_huggingface_token() or ""
            if not accepted.get():
                messagebox.showwarning("Lizenzbestätigung", "Bitte akzeptiere zuerst die Lizenzbedingungen auf der Modellseite.", parent=dialog)
                return
            from core.sonicmaster_manager import sonicmaster_install_status
            assets_ready = sonicmaster_install_status()["assets_ready"]
            if not token.startswith("hf_") and not sonicmaster_install_status().get("vae_ready", False):
                messagebox.showwarning("Read-Token fehlt", "Für den noch fehlenden Stable-Audio-VAE ist ein Hugging-Face-Read-Token mit akzeptierter Stability-AI-Freigabe erforderlich. Bereits lokal vorhandene Modelle kannst du über 'Vorhandene lokale Modelle einbinden' registrieren.", parent=dialog)
                if token_entry is not None:
                    token_entry.focus_set()
                return
            if free_gb < 14 and not messagebox.askyesno(
                "Wenig freier Speicher",
                f"Es sind nur {free_gb:.1f} GB frei. Empfohlen sind mindestens 14 GB. Trotzdem versuchen?",
                parent=dialog,
            ):
                return
            close_dialog()
            self._start_sonicmaster_setup(token, resume_pipeline=resume_pipeline)

        ctk.CTkButton(buttons, text="Minimieren", fg_color=PANEL_ALT,
                      command=minimize_dialog).pack(side="left")
        ctk.CTkButton(buttons, text="Abbrechen", fg_color=PANEL_ALT,
                      command=close_dialog).pack(side="right", padx=(8, 0))
        ctk.CTkButton(buttons, text="Jetzt lokal herunterladen und installieren", fg_color=BLUE,
                      command=begin_setup).pack(side="right")

    def _start_sonicmaster_setup(self, token: str | None, *, resume_pipeline: bool):
        if self.sonicmaster_setup_busy:
            return
        self.sonicmaster_setup_busy = True
        self.sonicmaster_setup_resume_pipeline = bool(resume_pipeline)
        window = ctk.CTkToplevel(self)
        self.sonicmaster_setup_window = window
        window.title("MusicRipper – SonicMaster wird eingerichtet")
        window.geometry("680x310")
        window.minsize(560, 260)
        window.resizable(True, True)
        window.configure(fg_color=BG)
        # Installation runs in a worker thread; the progress window is
        # intentionally non-modal and can be minimized without stopping it.
        window.protocol("WM_DELETE_WINDOW", lambda: window.iconify() if window.winfo_exists() else None)
        Label(window, text="SONICMASTER WIRD LOKAL EINGERICHTET", text_color=TEXT,
                     font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", padx=24, pady=(24, 10))
        self.sonicmaster_setup_label = Label(
            window, text="Prüfe Python-Laufzeit und lokalen Speicher ...",
            text_color=MUTED, wraplength=560, justify="left",
        )
        self.sonicmaster_setup_label.pack(anchor="w", padx=24, pady=(0, 16))
        self.sonicmaster_setup_progress = ctk.CTkProgressBar(window, mode="indeterminate", height=12)
        self.sonicmaster_setup_progress.pack(fill="x", padx=24, pady=(0, 18))
        self.sonicmaster_setup_progress.start()
        footer = ctk.CTkFrame(window, fg_color="transparent")
        footer.pack(fill="x", padx=24, pady=(6, 14))
        Label(
            footer, text="Einmaliger Download. Anschließend läuft die Musikverarbeitung lokal/offline.",
            text_color=GREEN, wraplength=450, justify="left",
        ).pack(side="left", anchor="w")
        ctk.CTkButton(
            footer, text="Minimieren", width=110, fg_color=PANEL_ALT,
            command=window.iconify,
        ).pack(side="right")

        def worker():
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8:replace"
            env["HF_HUB_DISABLE_TELEMETRY"] = "1"
            env["DO_NOT_TRACK"] = "1"
            if token:
                env["MUSICRIPPER_HF_TOKEN"] = token
            command = ([sys.executable, "--sonicmaster-setup"] if getattr(sys, "frozen", False)
                   else [sys.executable, "-m", "core.sonicmaster_setup"])
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            try:
                process = subprocess.Popen(
                    command, cwd=str(BASE_DIR), env=env,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                    creationflags=creationflags,
                )
                lines = []
                assert process.stdout is not None
                for raw in process.stdout:
                    line = raw.strip()
                    if not line:
                        continue
                    if line.startswith("MR_SETUP|"):
                        payload = line.split("|", 1)[1]
                        if payload.startswith("ERROR|"):
                            lines.append(payload.removeprefix("ERROR|").strip())
                            lines = lines[-12:]
                            self.events.put(("sonicmaster_setup_status", "Einrichtung meldet einen Fehler; Details werden gesammelt ..."))
                        elif payload.startswith("ASSET|PROGRESS|"):
                            parts = payload.split("|", 3)
                            try:
                                percent = max(0, min(100, int(parts[2])))
                            except (IndexError, ValueError):
                                percent = 0
                            detail = parts[3] if len(parts) > 3 else "Modellgewichte"
                            self.events.put(("sonicmaster_setup_progress", percent, detail))
                        else:
                            self.events.put(("sonicmaster_setup_status", payload))
                    else:
                        lines.append(line)
                        lines = lines[-12:]
                code = process.wait()
                if code != 0:
                    raise RuntimeError("\n".join(lines[-8:]) or f"Setup beendet mit Exitcode {code}.")
                self.events.put(("sonicmaster_setup_done", True, "SonicMaster wurde lokal installiert und geprüft."))
            except Exception as exc:
                self.events.put(("sonicmaster_setup_done", False, str(exc)))

        threading.Thread(target=worker, name="MusicRipper-SonicMaster-Setup", daemon=True).start()

    def _prompt_partitur_setup(self, model_size: str = "medium", *, resume_pipeline: bool = False):
        """Ask once, then guide the user through the gated model's one-time setup."""
        if self.partitur_setup_busy:
            return
        package_missing = importlib.util.find_spec("muscriptor") is None
        from core.model_manager import find_partitur_weights
        weights_missing = find_partitur_weights(model_size) is None
        if weights_missing and self.partitur_access_blocked:
            try:
                webbrowser.open(_partitur_model_url(model_size))
            except Exception:
                pass
            detail = self.partitur_access_block_reason or (
                "Hugging Face hat den Zugriff auf MuScriptor mit HTTP 401/403 verweigert."
            )
            retry = messagebox.askyesno(
                "MuScriptor-Zugriff noch nicht bestätigt",
                "MusicRipper hat beim letzten Versuch HTTP 401/403 erhalten.\n\n"
                "Es wird deshalb kein weiterer Download automatisch gestartet. "
                "Die passende Modellseite wurde geöffnet. Melde dich dort mit genau dem Konto an, "
                "zu dem dein Read-Token gehört, und akzeptiere die Freigabe für "
                f"MuScriptor/muscriptor-{model_size}.\n\n"
                f"Letzte Meldung: {detail[:700]}\n\n"
                "Hast du die Kontofreigabe inzwischen bestätigt und möchtest den Zugriff jetzt einmal erneut prüfen?",
            )
            if not retry:
                self._set_status("MuScriptor-Download pausiert: Kontofreigabe fehlt oder wurde noch nicht erneut geprüft.")
                if resume_pipeline and messagebox.askyesno(
                    "Ohne KI-Partitur fortfahren?",
                    "Möchtest du die übrigen ausgewählten Verarbeitungsschritte ohne KI-Partitur starten?",
                ):
                    score_var = getattr(self, "task_vars", {}).get("score")
                    if score_var is not None:
                        score_var.set(False)
                    self.task_selection["score"] = False
                    self.after(120, self.start_pipeline)
                return
            self.partitur_access_blocked = False
            self.partitur_access_block_reason = ""
            settings = _read_settings()
            settings["partitur_access_blocked"] = False
            settings["partitur_access_block_reason"] = ""
            _write_settings(settings)

        if not package_missing and not weights_missing:
            if resume_pipeline:
                self.after(100, self.start_pipeline)
            return

        components = []
        if package_missing:
            components.append("die optionale MuScriptor-Softwarekomponente")
        if weights_missing:
            components.append(f"die MuScriptor-{model_size.title()}-Modellgewichte")
        details = " und ".join(components) or "die fehlenden Partitur-Komponenten"
        answer = messagebox.askyesno(
            "KI-Partitur einmalig einrichten?",
            "Für die KI-Partitur fehlen noch " + details + ".\n\n"
            "MusicRipper kann Installation und Modelldownload jetzt selbst im Hintergrund übernehmen.\n\n"
            "Wichtig: Für MuScriptor musst du auf GENAU DIESER Modellseite "
            f"(MuScriptor/muscriptor-{model_size}) angemeldet sein und dort zuerst "
            "'Agree to share your Hugging Face information' bzw. 'Agree and access repository' bestätigen. "
            "Erst danach darf dein Read-Token die Gewichte laden. Der Token muss zum selben Hugging-Face-Konto gehören. "
            "Die CC BY-NC 4.0-Lizenz ist nicht kommerziell.\n\n"
            "Das ist eine andere Freigabe als die Stable-Audio-VAE-Lizenz für SonicMaster. "
            "Nur MuScriptor-Modellgewichte werden heruntergeladen; deine Audiodateien bleiben lokal.\n\n"
            "Möchtest du die Einrichtung jetzt starten?",
        )
        if not answer:
            self._set_status("KI-Partitur bleibt nicht eingerichtet. Andere Funktionen bleiben verfügbar.")
            if resume_pipeline:
                continue_without_score = messagebox.askyesno(
                    "Ohne KI-Partitur fortfahren?",
                    "Ohne MuScriptor kann MusicRipper keine mehrstimmige KI-Partitur erzeugen.\n\n"
                    "Möchtest du die übrigen ausgewählten Verarbeitungsschritte ohne Partitur starten?",
                )
                if continue_without_score:
                    score_var = getattr(self, "task_vars", {}).get("score")
                    if score_var is not None:
                        score_var.set(False)
                    self.task_selection["score"] = False
                    self.after(120, self.start_pipeline)
            else:
                messagebox.showinfo(
                    "KI-Partitur nicht verfügbar",
                    "Die KI-Partitur wurde nicht eingerichtet und kann deshalb noch nicht verwendet werden.\n\n"
                    "Alle anderen Funktionen bleiben verfügbar. Du kannst die Einrichtung später im Partitur-Bereich starten.",
                )
            return

        self.partitur_setup_resume_pipeline = bool(resume_pipeline)
        self.partitur_setup_model_size = model_size
        if weights_missing:
            try:
                webbrowser.open(_partitur_model_url(model_size))
                if not self._cached_huggingface_token():
                    webbrowser.open(HF_TOKEN_URL)
            except Exception:
                pass
        self._open_partitur_access_dialog(model_size, package_missing, weights_missing)

    def _open_partitur_access_dialog(self, model_size: str, package_missing: bool, weights_missing: bool):
        dialog = ctk.CTkToplevel(self)
        dialog.title("MusicRipper – MuScriptor-Zugang")
        dialog.geometry("760x590")
        dialog.minsize(680, 520)
        dialog.resizable(True, True)
        dialog.configure(fg_color=BG)
        dialog.grid_columnconfigure(0, weight=1)
        dialog.protocol("WM_DELETE_WINDOW", dialog.iconify)

        Label(dialog, text="EINMALIGE MODELLFREIGABE", text_color=TEXT,
                     font=ctk.CTkFont(size=23, weight="bold")).pack(anchor="w", padx=24, pady=(22, 6))
        if weights_missing:
            Label(
                dialog,
                text=(
                    "MuScriptor ist auf Hugging Face zugriffsbeschränkt. Öffne GENAU die Modellseite "
                    f"MuScriptor/muscriptor-{model_size}, melde dich mit dem Konto an, zu dem dein Read-Token gehört, "
                    "und klicke dort auf 'Agree to share your Hugging Face information' bzw. "
                    "'Agree and access repository'. Bestätige die CC BY-NC 4.0-Bedingungen. "
                    "Ein Read-Token allein schaltet den Modellzugriff nicht frei; der Kontozugriff muss zuerst "
                    "auf dieser Modellseite akzeptiert werden."
                ),
                text_color=MUTED, wraplength=610, justify="left"
            ).pack(anchor="w", padx=24, pady=(0, 14))

            links = ctk.CTkFrame(dialog, fg_color="transparent")
            links.pack(fill="x", padx=20, pady=(0, 12))
            ctk.CTkButton(links, text="MuScriptor-Lizenzseite öffnen", fg_color=PANEL_ALT,
                          command=lambda: webbrowser.open(_partitur_model_url(model_size))).pack(side="left", padx=4)
            ctk.CTkButton(links, text="Read-Token erstellen", fg_color=PANEL_ALT,
                          command=lambda: webbrowser.open(HF_TOKEN_URL)).pack(side="left", padx=4)
            ctk.CTkButton(links, text="Lokales MuScriptor-Modell einbinden", fg_color=PANEL_ALT,
                          command=lambda: self._open_local_model_import_dialog("partitur")).pack(side="left", padx=4)
            ctk.CTkButton(links, text="Modellordner öffnen", fg_color=PANEL_ALT,
                          command=self._open_local_model_folder).pack(side="left", padx=4)

        cached_token_value = self._read_cached_huggingface_token() or ""
        cached_token = bool(cached_token_value)
        token_var = ctk.StringVar(value=cached_token_value)
        if weights_missing:
            Label(dialog, text=(
                "Hugging-Face-Zugang ist lokal vorhanden." if cached_token else
                "Füge hier deinen Hugging-Face-Read-Token ein. Er wird nur lokal in der offiziellen Hugging-Face-Anmeldung gespeichert und nicht in MusicRippers Einstellungen geschrieben."
            ), text_color=GREEN if cached_token else TEXT, wraplength=610, justify="left"
            ).pack(anchor="w", padx=24, pady=(6, 6))
            token_row = ctk.CTkFrame(dialog, fg_color="transparent")
            token_row.pack(fill="x", padx=24, pady=(0, 14))
            token_entry = ctk.CTkEntry(token_row, textvariable=token_var, show="•", height=40,
                                       placeholder_text="hf_… Read-Token hier einfügen")
            token_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
            def paste_partitur_token():
                try:
                    value = dialog.clipboard_get().strip()
                except Exception:
                    value = ""
                if not value:
                    messagebox.showwarning("Zwischenablage leer", "In der Zwischenablage wurde kein Text gefunden.", parent=dialog)
                    return
                token_var.set(value)
                token_entry.focus_set()
            def toggle_partitur_token():
                hidden = bool(token_entry.cget("show"))
                token_entry.configure(show="" if hidden else "•")
                token_visibility.configure(text="Verbergen" if hidden else "Anzeigen")
            ctk.CTkButton(token_row, text="Einfügen", width=90, fg_color=PANEL_ALT,
                          command=paste_partitur_token).pack(side="left", padx=(0, 7))
            token_visibility = ctk.CTkButton(token_row, text="Anzeigen", width=94, fg_color=PANEL_ALT,
                                             command=toggle_partitur_token)
            token_visibility.pack(side="left")
            accepted_var = ctk.BooleanVar(value=False)
            ctk.CTkCheckBox(
                dialog, text=(
                    f"Ich habe auf MuScriptor/muscriptor-{model_size} die Kontofreigabe "
                    "('Agree to share your Hugging Face information') und die CC BY-NC 4.0-Bedingungen bestätigt."
                ),
                variable=accepted_var, text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold"),
            ).pack(anchor="w", padx=24, pady=(0, 16))
        else:
            accepted_var = ctk.BooleanVar(value=True)
            Label(
                dialog,
                text="Die Modellgewichte sind bereits lokal vorhanden. Es wird nur die fehlende MuScriptor-Softwarekomponente installiert.",
                text_color=GREEN, wraplength=610, justify="left"
            ).pack(anchor="w", padx=24, pady=(8, 20))

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(fill="x", padx=20, pady=(0, 20))
        def cancel():
            dialog.destroy()
        def continue_setup():
            token = token_var.get().strip()
            if not accepted_var.get():
                messagebox.showwarning("Modellfreigabe", "Bitte bestätige zuerst, dass du die Modellbedingungen gelesen und akzeptiert hast.", parent=dialog)
                return
            if weights_missing and not cached_token and not token:
                messagebox.showwarning("Hugging-Face-Token fehlt", "Bitte füge einen Read-Token ein oder melde dich zuerst über Hugging Face an.", parent=dialog)
                return
            dialog.destroy()
            self._start_partitur_setup(model_size, token or None, package_missing, weights_missing)

        ctk.CTkButton(buttons, text="Minimieren", fg_color=PANEL_ALT,
                      command=dialog.iconify).pack(side="left")
        ctk.CTkButton(buttons, text="Abbrechen", fg_color=PANEL_ALT, command=cancel).pack(side="right", padx=(8, 0))
        ctk.CTkButton(buttons, text="Jetzt im Hintergrund einrichten", fg_color=BLUE,
                      command=continue_setup).pack(side="right")

    def _start_partitur_setup(self, model_size: str, token: str | None,
                              install_package: bool, download_weights: bool):
        if self.partitur_setup_busy:
            return
        self.partitur_setup_busy = True
        self.partitur_setup_model_size = model_size
        window = ctk.CTkToplevel(self)
        self.partitur_setup_window = window
        window.title(f"MusicRipper – MuScriptor {model_size.title()} einrichten")
        window.geometry("700x500")
        window.minsize(650, 460)
        window.resizable(True, True)
        window.transient(self)
        window.configure(fg_color=BG)
        window.protocol("WM_DELETE_WINDOW", window.iconify)
        Label(window, text="MU-SCRIPTOR WIRD EINGERICHTET", text_color=TEXT,
                     font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", padx=24, pady=(24, 10))
        steps = ctk.CTkFrame(window, fg_color=PANEL, corner_radius=11)
        steps.pack(fill="x", padx=20, pady=(0, 12))
        Label(steps, text="DAS PASSIERT JETZT SCHRITT FÜR SCHRITT", text_color=CYAN,
                     font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", padx=15, pady=(12, 4))
        Label(
            steps,
            text=(
                f"1. Freigabe prüfen: MusicRipper prüft den Zugriff auf genau MuScriptor/muscriptor-{model_size}.\n"
                f"2. Modell laden: Die Gewichte werden in deinem gewählten Modellordner gespeichert:\n   {self.model_root}\\MuScriptor\n"
                "3. Software einrichten: Die MuScriptor-Python-Komponente wird bei Bedarf installiert.\n"
                "4. Offline-Test: MusicRipper prüft, ob das Modell lokal gefunden werden kann."
            ),
            text_color=TEXT, wraplength=640, justify="left",
        ).pack(anchor="w", padx=15, pady=(0, 12))
        self.partitur_setup_label = Label(window, text="Vorbereitung ...", text_color=MUTED,
                                                 wraplength=640, justify="left")
        self.partitur_setup_label.pack(anchor="w", padx=24, pady=(0, 16))
        self.partitur_setup_progress = ctk.CTkProgressBar(window, mode="indeterminate", height=12)
        self.partitur_setup_progress.pack(fill="x", padx=24, pady=(0, 18))
        self.partitur_setup_progress.start()
        footer = ctk.CTkFrame(window, fg_color="transparent")
        footer.pack(fill="x", padx=24, pady=(4, 12))
        Label(footer, text="Einmalige Einrichtung. Danach bleibt das Modell lokal; Songs werden nicht hochgeladen.",
                     text_color=GREEN, wraplength=470, justify="left").pack(side="left", anchor="w")
        ctk.CTkButton(footer, text="Minimieren", width=105, fg_color=PANEL_ALT,
                      command=window.iconify).pack(side="right")
        window.update_idletasks()
        window.lift()
        try:
            window.attributes("-topmost", True)
            window.after(700, lambda: window.attributes("-topmost", False) if window.winfo_exists() else None)
        except Exception:
            pass

        def worker():
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8:replace"
            env["HF_HUB_DISABLE_TELEMETRY"] = "1"
            env["DO_NOT_TRACK"] = "1"
            if token:
                env["MUSICRIPPER_HF_TOKEN"] = token

            def run_command(command, label):
                self.events.put(("partitur_setup_status", label, None))
                startupinfo = None
                creationflags = 0
                if os.name == "nt":
                    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                process = subprocess.Popen(
                    command, cwd=str(BASE_DIR), env=env, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                    bufsize=1, startupinfo=startupinfo, creationflags=creationflags,
                )
                last_lines = []
                assert process.stdout is not None
                for raw in process.stdout:
                    line = raw.strip()
                    if not line:
                        continue
                    last_lines.append(line)
                    last_lines = last_lines[-10:]
                    if line.startswith("MR_PROGRESS|"):
                        parts = line.split("|", 2)
                        try:
                            percent = max(0, min(100, int(parts[1])))
                        except (IndexError, ValueError):
                            percent = None
                        text_value = parts[2] if len(parts) > 2 else "Modellgewichte"
                        self.events.put(("partitur_setup_status", f"Modell-Download: {text_value}", percent))
                    elif line.startswith("MR_STATUS|"):
                        self.events.put(("partitur_setup_status", line.split("|", 1)[1], None))
                    elif line.startswith("MR_ERROR|"):
                        self.events.put(("partitur_setup_status", line.split("|", 1)[1], None))
                    else:
                        self.events.put(("partitur_setup_status", line[-200:], None))
                return process.wait(), "\n".join(last_lines)

            try:
                # Check repository authorization and fetch the gated weights before
                # installing the large optional PyTorch/MuScriptor stack. A 403 must
                # not trigger unnecessary multi-GB package installation.
                if download_weights:
                    code, output = run_command(
                        [sys.executable, "-m", "core.partitur_setup", model_size],
                        f"Prüfe Freigabe und lade MuScriptor {model_size.title()} lokal herunter ...",
                    )
                    if code != 0:
                        raise RuntimeError(
                            "Modelldownload fehlgeschlagen. Bei HTTP 401/403 wurde der Zugriff verweigert. "
                            "MusicRipper speichert diesen Status und versucht es nicht erneut, bis du die "
                            "Freigabe auf der offiziellen Modellseite bestätigt und einen neuen Prüfversuch gestartet hast.\n\n" + output
                        )
                if install_package:
                    uv_exe = shutil.which("uv")
                    if not uv_exe:
                        local_uv_candidates = [
                            Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / "uv" / "uv.exe",
                            Path.home() / ".local" / "bin" / "uv.exe",
                        ]
                        uv_exe = next((str(item) for item in local_uv_candidates if item.is_file()), None)
                    if uv_exe:
                        code, output = run_command([uv_exe, "sync", "--extra", "partitur-ai", "--no-progress"],
                                                   "Installiere MuScriptor und benötigte Laufzeit ...")
                    else:
                        code, output = run_command([sys.executable, "-m", "pip", "install", "muscriptor==0.4.0"],
                                                   "Installiere MuScriptor mit dem lokalen Python ...")
                    if code != 0:
                        raise RuntimeError("Installation der MuScriptor-Komponente fehlgeschlagen.\n" + output)
                self.events.put(("partitur_setup_done", True, "MuScriptor wurde lokal eingerichtet."))
            except Exception as exc:
                self.events.put(("partitur_setup_done", False, str(exc)))

        threading.Thread(target=worker, name="MusicRipper-Partitur-Setup", daemon=True).start()

    def _build_mastering_controls(self, parent):
        Label(parent, text="Mastering-Profil (genau eine Auswahl)",
                     text_color=MUTED, font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=18)
        label = next((name for name, key in MASTERING_OPTIONS.items() if key == self.mastering_mode),
                     "Auto-Master (transparent & Analyse)")
        self.mastering_mode_var = ctk.StringVar(value=label)
        ctk.CTkOptionMenu(
            parent, variable=self.mastering_mode_var, values=list(MASTERING_OPTIONS),
            command=self._on_mastering_mode_change, width=320, height=40,
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=18, pady=(7, 12))
        ctk.CTkButton(parent, text="▾  Erweiterte Einstellungen ein-/ausblenden",
                      fg_color=PANEL_ALT, hover_color="#233C54",
                      command=self._toggle_mastering_details).pack(anchor="w", padx=18, pady=(0, 12))
        self.mastering_detail_frame = ctk.CTkFrame(parent, fg_color=PANEL_ALT, corner_radius=10)
        if self.mastering_details_expanded:
            self.mastering_detail_frame.pack(fill="x", padx=18, pady=(0, 16))
        intensity_row = ctk.CTkFrame(self.mastering_detail_frame, fg_color="transparent")
        intensity_row.pack(fill="x", padx=14, pady=(12, 4))
        Label(intensity_row, text="Intensität", text_color=TEXT,
                     font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        self.mastering_intensity_label = Label(intensity_row, text=f"{self.mastering_intensity:.0%}", text_color=CYAN)
        self.mastering_intensity_label.pack(side="right")
        self.mastering_intensity_slider = ctk.CTkSlider(
            self.mastering_detail_frame, from_=0.1, to=1.0, number_of_steps=18,
            command=self._on_mastering_intensity_change
        )
        self.mastering_intensity_slider.set(self.mastering_intensity)
        self.mastering_intensity_slider.pack(fill="x", padx=14, pady=(0, 12))
        target_row = ctk.CTkFrame(self.mastering_detail_frame, fg_color="transparent")
        target_row.pack(fill="x", padx=14, pady=(0, 4))
        Label(target_row, text="Ziel-Lautheit (Streaming-Profil)", text_color=TEXT,
                     font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        self.mastering_lufs_label = Label(target_row, text=f"{self.mastering_target_lufs:.1f} LUFS", text_color=CYAN)
        self.mastering_lufs_label.pack(side="right")
        self.mastering_lufs_slider = ctk.CTkSlider(
            self.mastering_detail_frame, from_=-18, to=-9, number_of_steps=18,
            command=self._on_mastering_lufs_change
        )
        self.mastering_lufs_slider.set(self.mastering_target_lufs)
        self.mastering_lufs_slider.pack(fill="x", padx=14, pady=(0, 14))
        Label(parent, text="Das Original bleibt unverändert. WAV-Master, vollständige MP3, MP3-Vorschau und TXT-Bericht werden separat gespeichert.",
                     text_color=GREEN, wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 16))

    def _on_mastering_mode_change(self, label: str):
        self.mastering_mode = MASTERING_OPTIONS.get(label, "auto")
        self._save_mastering_settings()
        self._set_status(f"Mastering-Profil gewählt: {label}")

    def _on_mastering_intensity_change(self, value: float):
        self.mastering_intensity = float(value)
        if hasattr(self, "mastering_intensity_label") and self.mastering_intensity_label.winfo_exists():
            self.mastering_intensity_label.configure(text=f"{self.mastering_intensity:.0%}")
        self._save_mastering_settings()

    def _on_mastering_lufs_change(self, value: float):
        self.mastering_target_lufs = round(float(value), 1)
        if hasattr(self, "mastering_lufs_label") and self.mastering_lufs_label.winfo_exists():
            self.mastering_lufs_label.configure(text=f"{self.mastering_target_lufs:.1f} LUFS")
        self._save_mastering_settings()

    def _toggle_mastering_details(self):
        self.mastering_details_expanded = not self.mastering_details_expanded
        if self.mastering_details_expanded:
            self.mastering_detail_frame.pack(fill="x", padx=18, pady=(0, 16))
        else:
            self.mastering_detail_frame.pack_forget()

    def _page_hardware(self):
        panel = self._panel(self.page_host, "SYSTEMÜBERSICHT",
                            "Die Erkennung läuft lokal. Die angezeigte GPU-Beschleunigung wird nur genutzt, wenn ein passender ONNX-Provider installiert ist.")
        panel.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.hardware_text = ctk.CTkTextbox(panel, height=280, fg_color="#0B1420",
                                            text_color=TEXT, font=ctk.CTkFont(size=13),
                                            corner_radius=10)
        self.hardware_text.pack(fill="both", expand=True, padx=18, pady=(4, 16))
        self.hardware_text.insert("end", "Hardware-Erkennung läuft ...")
        self.hardware_text.configure(state="disabled")
        self._render_hardware_summary()
        ctk.CTkButton(panel, text="Hardware erneut erkennen", fg_color=BLUE,
                      command=self._refresh_hardware).pack(anchor="w", padx=18, pady=(0, 16))

        model = self._panel(self.page_host, "KI-MODELLE",
                            "Demucs FT verbessert die Quellentrennung. Basic Pitch bleibt der Notenerkenner; die neue Verarbeitung trennt zuerst die Spuren, damit die Notenerkennung weniger Störungen hat.")
        model.grid(row=1, column=0, sticky="ew", pady=12)
        Label(model, text="Demucs FT: ca. 660 MB zusätzlicher Modellcache. "
                         "Whisper large-v3-turbo: Download beim ersten Einsatz. "
                         "Modelle werden lokal gespeichert.",
                         text_color=MUTED, wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 16))

    def _page_models(self):
        policy = self._panel(
            self.page_host, "LOKALE MODELLPOLITIK",
            "Alle Inferenz läuft auf deinem PC. Internet wird nur nach deiner Bestätigung benötigt, wenn ausgewählte Modellgewichte lokal fehlen.",
        )
        policy.grid(row=0, column=0, sticky="ew", pady=(0, 12))

        controls = ctk.CTkFrame(policy, fg_color="transparent")
        controls.pack(fill="x", padx=18, pady=(2, 14))
        controls.grid_columnconfigure(1, weight=1)

        Label(controls, text="Modell nach Leerlauf entladen", text_color=TEXT,
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, sticky="w", pady=7)
        idle_label = {0: "Sofort", 600: "10 Minuten"}.get(self.model_idle_unload_seconds, "Bis Programmende")
        self.idle_unload_var = ctk.StringVar(value=idle_label)
        ctk.CTkOptionMenu(controls, variable=self.idle_unload_var,
                          values=["Sofort", "10 Minuten", "Bis Programmende"], width=190,
                          command=self._on_idle_unload_change).grid(row=0, column=1, sticky="e", pady=7)

        Label(controls, text="GPU-Verwendung", text_color=TEXT,
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=1, column=0, sticky="w", pady=7)
        gpu_label = {
            "cpu": "CPU verwenden",
            "directml": "DirectML fest testen",
        }.get(self.gpu_policy, "Automatisch testen (CPU-Fallback)")
        self.gpu_policy_var = ctk.StringVar(value=gpu_label)
        ctk.CTkOptionMenu(controls, variable=self.gpu_policy_var,
                          values=["Automatisch testen (CPU-Fallback)", "DirectML fest testen", "CPU verwenden"], width=260,
                          command=self._on_gpu_policy_change).grid(row=1, column=1, sticky="e", pady=7)

        Label(controls, text="Fehlende Modellgewichte", text_color=TEXT,
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=2, column=0, sticky="w", pady=7)
        self.download_policy_var = ctk.StringVar(value="Vor jedem Download fragen")
        ctk.CTkOptionMenu(controls, variable=self.download_policy_var,
                          values=["Vor jedem Download fragen"], width=260,
                          command=lambda _value: self._save_mastering_settings()).grid(row=2, column=1, sticky="e", pady=7)

        Label(controls, text="Qualitätsprofil", text_color=TEXT,
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=3, column=0, sticky="w", pady=7)
        self.quality_profile_var = ctk.StringVar(value="Maximale Qualität")
        ctk.CTkOptionMenu(controls, variable=self.quality_profile_var,
                          values=["Maximale Qualität"], width=260,
                          command=lambda _value: self._save_mastering_settings()).grid(row=3, column=1, sticky="e", pady=7)

        Label(controls, text="Freie RAM-Sicherheitsreserve", text_color=TEXT,
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=4, column=0, sticky="w", pady=7)
        self.ram_reserve_var = ctk.StringVar(value=f"{self.ram_reserve_gb:.0f} GB")
        ctk.CTkOptionMenu(controls, variable=self.ram_reserve_var,
                          values=["4 GB", "6 GB", "8 GB", "10 GB"], width=190,
                          command=self._on_ram_reserve_change).grid(row=4, column=1, sticky="e", pady=7)

        self.resource_text = Label(policy, text="Speicherstatus wird ermittelt ...",
                                          text_color=MUTED, justify="left", anchor="w",
                                          wraplength=900)
        self.resource_text.pack(fill="x", padx=18, pady=(0, 8))
        ctk.CTkButton(policy, text="Speicherstatus aktualisieren", fg_color=PANEL_ALT,
                      command=self._refresh_model_inventory).pack(anchor="w", padx=18, pady=(0, 12))

        root_panel = self._panel(
            self.page_host, "ZENTRALER KI-MODELLORDNER",
            "Alle KI-Gewichte sollen hier lokal liegen. 'Modelle einlesen' durchsucht diesen Ordner vollständig einschließlich seiner Unterordner.",
        )
        root_panel.grid(row=1, column=0, sticky="ew", pady=12)
        model_root_label = Label(root_panel, text=str(self.model_root), text_color=TEXT,
                                        wraplength=900, justify="left", anchor="w")
        model_root_label.pack(fill="x", padx=18, pady=(2, 10))
        self._model_root_labels.append(model_root_label)
        root_buttons = ctk.CTkFrame(root_panel, fg_color="transparent")
        root_buttons.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkButton(root_buttons, text="Ordner auswählen", fg_color=PANEL_ALT,
                      command=self._choose_model_folder).pack(side="left", padx=(0, 8))
        model_scan_button = ctk.CTkButton(root_buttons, text="Modelle einlesen", fg_color=BLUE,
                                          command=self._scan_local_models)
        model_scan_button.pack(side="left")
        self._model_scan_buttons.append(model_scan_button)

        inventory_panel = self._panel(self.page_host, "LOKALE MODELLBIBLIOTHEK",
                                      "Die Prüfung durchsucht ausschließlich lokale Modellordner und Caches. Fehlende Einträge erhalten rechts eine Schaltfläche zum Einrichten oder Laden; jeder Download wird vorher bestätigt. Es gibt keine Hintergrundverbindungen und keine automatische Update-Abfrage.")
        inventory_panel.grid(row=2, column=0, sticky="ew", pady=12)
        self.model_inventory_frame = ctk.CTkFrame(inventory_panel, fg_color="transparent")
        self.model_inventory_frame.pack(fill="x", padx=14, pady=(0, 4))
        Label(inventory_panel,
                     text=f"Mastering in Version {APP_VERSION}: SonicMaster, DAMP ML oder DSP sind wählbar, abhängig vom Installationsstatus. Experimentelle Kandidaten werden erst nach Integrationstests freigegeben.",
                     text_color=MUTED, wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 14))
        self._refresh_model_inventory()

        note = self._panel(self.page_host, "MODELLWECHSEL UND RAM",
                           "Es läuft immer nur ein Modell-Worker. Beim Wechsel auf ein anderes großes Modell wird der bisherige Prozess beendet und sein RAM-/GPU-Speicher freigegeben. Bei gleicher Modellphase bleibt der Worker für die ganze Song-Warteschlange erhalten.")
        note.grid(row=3, column=0, sticky="ew", pady=12)
        Label(note, text="Mastering-Auswahl: SonicMaster (neuronales Audiomodell), DAMP ML (lokale, ML-bewertete Parameteroptimierung; nicht generativ; CPU-intensiv; AGPL-3.0) oder transparentes DSP. Fehlende Engine-Komponenten werden erst nach deiner Bestätigung lokal eingerichtet. Auf der Radeon 780M nutzt SonicMaster zunächst CPU; DAMP ML arbeitet CPU-basiert.",
                     text_color=ORANGE, wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 16))

    def _on_idle_unload_change(self, value: str):
        self.model_idle_unload_seconds = {"Sofort": 0, "10 Minuten": 600, "Bis Programmende": 10**9}.get(value, 600)
        self.worker_manager.idle_unload_seconds = self.model_idle_unload_seconds
        self._save_mastering_settings()

    def _on_ram_reserve_change(self, value: str):
        try:
            self.ram_reserve_gb = float(value.replace(" GB", ""))
        except ValueError:
            self.ram_reserve_gb = 6.0
        self._save_mastering_settings()

    def _on_gpu_policy_change(self, value: str):
        self.gpu_policy = {
            "CPU verwenden": "cpu",
            "DirectML fest testen": "directml",
        }.get(value, "auto")
        self.demucs_provider_mode = {
            "cpu": "cpu", "directml": "directml", "auto": "recommended"
        }[self.gpu_policy]
        self._save_mastering_settings()

    def _refresh_model_inventory(self):
        if self.model_inventory_scan_active:
            return
        if not hasattr(self, "model_inventory_frame") or not self.model_inventory_frame.winfo_exists():
            return
        self.model_inventory_scan_active = True
        try:
            self.resource_text.configure(text="Lokale Modelle werden im Hintergrund gesucht ...")
        except Exception:
            pass

        def scan():
            try:
                models = get_model_catalog()
                state = resource_snapshot()
                self.events.put(("model_inventory", models, state, None))
            except Exception as exc:
                self.events.put(("model_inventory", [], None, str(exc)))

        threading.Thread(target=scan, name="MusicRipper-ModelInventory", daemon=True).start()

    def _render_model_inventory(self, models, state, error=None):
        self.model_inventory_scan_active = False
        if not hasattr(self, "model_inventory_frame") or not self.model_inventory_frame.winfo_exists():
            return
        for child in self.model_inventory_frame.winfo_children():
            child.destroy()
        if error:
            self.resource_text.configure(text=f"Modellinventar konnte nicht gelesen werden: {error}")
            return
        try:
            for item in models:
                row = ctk.CTkFrame(self.model_inventory_frame, fg_color=PANEL_ALT,
                                   corner_radius=10, border_width=1, border_color=BORDER)
                row.pack(fill="x", pady=5)
                header = ctk.CTkFrame(row, fg_color="transparent")
                header.pack(fill="x", padx=13, pady=(10, 2))
                Label(header, text=item.name, text_color=TEXT,
                             font=ctk.CTkFont(size=14, weight="bold")).pack(side="left", anchor="w")
                state_color = GREEN if item.status == "Installiert" else (ORANGE if item.integrated else MUTED)
                Label(header, text=f"{item.status} · {item.size_label}", text_color=state_color,
                             font=ctk.CTkFont(size=11, weight="bold")).pack(side="right", anchor="e")
                Label(row, text=item.purpose, text_color=MUTED,
                             font=ctk.CTkFont(size=12), wraplength=800,
                             justify="left").pack(anchor="w", padx=13, pady=(0, 3))
                if item.locations:
                    Label(row, text="Speicherort: " + item.locations[0], text_color="#7F93AA",
                                 font=ctk.CTkFont(size=10), wraplength=800,
                                 justify="left").pack(anchor="w", padx=13, pady=(0, 5))
                if item.license_note:
                    Label(row, text=item.license_note, text_color="#9AAABD",
                                 font=ctk.CTkFont(size=10), wraplength=800,
                                 justify="left").pack(anchor="w", padx=13, pady=(0, 6))
                actions = ctk.CTkFrame(row, fg_color="transparent")
                actions.pack(fill="x", padx=13, pady=(0, 10))
                active_model_ids = {
                    f"demucs-torch:{self.stem_model_name}" if self.stem_engine in {"torch", "pytorch"}
                    else f"demucs:{self.stem_model_name}",
                    f"qwen3-asr:{self.whisper_model_name.removeprefix('qwen3-asr-')}" if self.transcription_engine == "qwen3-asr"
                    else f"whisper:{self.whisper_model_name}",
                    self.mastering_engine,
                }
                is_active = item.model_id in active_model_ids and item.integrated
                if item.integrated:
                    ctk.CTkButton(
                        actions, text="Aktiv ausgewählt" if is_active else "Auswahl öffnen", width=160, height=29,
                        fg_color=GREEN if is_active else BLUE,
                        command=lambda model_id=item.model_id: self._select_catalog_model(model_id),
                    ).pack(side="left", padx=(0, 8))
                elif not item.integrated:
                    Label(actions, text="Noch keine ausführbare Engine – nicht für Verarbeitung auswählbar.",
                                 text_color=ORANGE, font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 8))
                if item.status != "Installiert":
                    if item.model_id.startswith(("demucs:", "demucs-torch:")):
                        action_text = "Stem-Einstellungen öffnen"
                        action_command = lambda: self._show_page("stems")
                    elif item.model_id in {"sonicmaster", "damp_ml", "muscriptor:medium", "muscriptor:small"}:
                        action_text = "Einrichten"
                        action_command = lambda model_id=item.model_id, model_item=item: self._install_catalog_model(model_id, model_item)
                    elif item.model_id.startswith("qwen3-asr:") and importlib.util.find_spec("qwen_asr") is None:
                        action_text = "Qwen-Engine einrichten"
                        action_command = lambda model_id=item.model_id: self._prompt_qwen_setup(resume_download_model=model_id)
                    elif item.model_id.startswith(("mastering:", "qwen3-asr:", "whisper:")):
                        action_text = "Modell laden / prüfen"
                        action_command = lambda model_id=item.model_id, model_item=item: self._install_catalog_model(model_id, model_item)
                    else:
                        action_text = "Über Funktionsseite prüfen"
                        action_command = lambda: messagebox.showinfo(
                            "Modellstatus", "Diese Komponente wird über die zugehörige Funktionsseite eingerichtet."
                        )
                    ctk.CTkButton(
                        actions, text=action_text, width=210, height=29, fg_color="#34485E",
                        command=action_command,
                    ).pack(side="left")
            self.resource_text.configure(
                text=(f"Dein KI-Modellordner: {self.model_root}\n"
                      f"RAM: {state.used_ram_gb:.1f} / {state.total_ram_gb:.1f} GB belegt  ·  "
                      f"{state.available_ram_gb:.1f} GB verfügbar ({state.ram_percent:.0f} %)\n"
                      f"DirectML: {'verfügbar' if state.directml_available else 'nicht verfügbar'}  ·  "
                      f"CUDA: {'verfügbar' if state.cuda_available else 'nicht verfügbar'}\n"
                      f"GPU-Speicher: {state.gpu_memory_note}\n"
                      "Downloads werden erst nach deiner Bestätigung gestartet. Ein Modell gilt erst als bereit, wenn Dateien und Engine geprüft wurden.")
            )
            self.model_inventory_last_scan = time.monotonic()
        except Exception as exc:
            self.resource_text.configure(text=f"Modellinventar konnte nicht dargestellt werden: {exc}")

    def _select_catalog_model(self, model_id: str):
        """Set the selected model in the corresponding tool page, not just in the catalog."""
        if model_id.startswith(("demucs:", "demucs-torch:")):
            self.stem_model_name = model_id.split(":", 1)[1]
            self._save_mastering_settings()
            self._show_page("stems")
            self._set_status(f"Stem-Modell ausgewählt: {self.stem_model_name}")
            return
        if model_id.startswith("qwen3-asr:"):
            self.transcription_engine = "qwen3-asr"
            self.whisper_model_name = "qwen3-asr-" + model_id.split(":", 1)[1]
            self._save_mastering_settings()
            self._show_page("transcription")
            self._set_status(f"Transkriptionsmodell ausgewählt: {self.whisper_model_name}")
            return
        if model_id.startswith("whisper:"):
            self.transcription_engine = "whisper"
            self.whisper_model_name = model_id.split(":", 1)[1]
            self._save_mastering_settings()
            self._show_page("transcription")
            self._set_status(f"Transkriptionsmodell ausgewählt: Whisper {self.whisper_model_name}")
            return
        if model_id in {"sonicmaster", "damp_ml", "dsp"}:
            self.mastering_engine = model_id
            self._save_mastering_settings()
            self._show_page("mastering")
            self._set_status(f"Mastering-Engine ausgewählt: {model_id}")
            return
        if model_id.startswith("mastering:"):
            messagebox.showinfo(
                "Noch nicht als Engine verfügbar",
                "Die Gewichte können heruntergeladen und geprüft werden. Der Kandidat ist aber noch nicht als vollständige Mastering-Engine integriert und kann deshalb nicht zur Songverarbeitung ausgewählt werden.",
            )

    def _show_catalog_model_download_window(self, model_name: str):
        """Show an understandable, non-blocking download window for local models."""
        self._close_catalog_model_download_window()
        window = ctk.CTkToplevel(self)
        self.catalog_model_download_window = window
        window.title(f"MusicRipper – {model_name} wird geladen")
        window.geometry("640x390")
        window.resizable(False, False)
        window.configure(fg_color=BG)
        # Do not mark the progress Toplevel as transient: Windows may hide it
        # from the taskbar and make minimizing/restoring unreliable.
        window.protocol("WM_DELETE_WINDOW", window.iconify)
        Label(
            window, text="MODELL WIRD EINGERICHTET", text_color=TEXT,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=24, pady=(20, 8))
        steps = ctk.CTkFrame(window, fg_color=PANEL, corner_radius=11)
        steps.pack(fill="x", padx=20, pady=(0, 12))
        Label(steps, text="WAS MACHT MUSICRIPPER GERADE?", text_color=CYAN,
                     font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", padx=15, pady=(12, 4))
        Label(
            steps,
            text=(
                "1. Download: Die ausgewählten Modell-Dateien werden aus der offiziellen Quelle geladen.\n"
                "2. Prüfung: MusicRipper prüft die Dateien und kontrolliert, ob sie vollständig sind.\n"
                f"3. Ablage: Das Modell wird in deinem gewählten Modellordner gespeichert:\n   {self.model_root}\n"
                "4. Status: MusicRipper prüft die erforderlichen Modelldateien. Eine Engine gilt erst nach einem eigenen Inferenztest als einsatzbereit."
            ),
            text_color=TEXT, wraplength=570, justify="left",
        ).pack(anchor="w", padx=15, pady=(0, 12))
        self.catalog_model_download_label = Label(
            window, text=f"Vorbereitung: {model_name} ...", text_color=MUTED,
            wraplength=580, justify="left",
        )
        self.catalog_model_download_label.pack(anchor="w", padx=24, pady=(0, 8))
        self.catalog_model_download_progress = ctk.CTkProgressBar(
            window, mode="indeterminate", height=12,
        )
        self.catalog_model_download_progress.pack(fill="x", padx=24, pady=(0, 6))
        self.catalog_model_download_progress.start()
        self.catalog_model_download_percent = Label(window, text="Fortschritt wird ermittelt ...",
                                                           text_color=MUTED, font=ctk.CTkFont(size=11))
        self.catalog_model_download_percent.pack(anchor="e", padx=24, pady=(0, 10))
        footer = ctk.CTkFrame(window, fg_color="transparent")
        footer.pack(fill="x", padx=24, pady=(0, 14))
        Label(
            footer, text="Du kannst das Fenster minimieren. Der Download läuft weiter. Deine Songs werden nicht hochgeladen.",
            text_color=GREEN, wraplength=440, justify="left",
        ).pack(side="left", anchor="w")
        self.catalog_model_download_cancel_button = ctk.CTkButton(
            footer, text="Download abbrechen", width=150, fg_color="#713747",
            hover_color="#8A4055", command=self._cancel_catalog_model_download,
        )
        self.catalog_model_download_cancel_button.pack(side="right", padx=(0, 8))
        ctk.CTkButton(footer, text="Minimieren", width=105, fg_color=PANEL_ALT,
                      command=window.iconify).pack(side="right", padx=(0, 8))
        window.update_idletasks()
        window.lift()
        try:
            window.attributes("-topmost", True)
            window.after(700, lambda: window.attributes("-topmost", False) if window.winfo_exists() else None)
        except Exception:
            pass

    def _close_catalog_model_download_window(self):
        progress = getattr(self, "catalog_model_download_progress", None)
        if progress is not None:
            try:
                progress.stop()
            except Exception:
                pass
        window = getattr(self, "catalog_model_download_window", None)
        if window is not None:
            try:
                if window.winfo_exists():
                    window.destroy()
            except Exception:
                pass
        self.catalog_model_download_window = None
        self.catalog_model_download_label = None
        self.catalog_model_download_progress = None
        self.catalog_model_download_percent = None
        self.catalog_model_download_cancel_button = None

    def _cancel_catalog_model_download(self):
        event = getattr(self, "catalog_model_download_cancel_event", None)
        if event is not None and not event.is_set():
            event.set()
            label = getattr(self, "catalog_model_download_label", None)
            if label is not None and label.winfo_exists():
                label.configure(text="Abbruch angefordert. Die aktuelle Datei wird sicher gestoppt ...")
            button = getattr(self, "catalog_model_download_cancel_button", None)
            if button is not None and button.winfo_exists():
                button.configure(state="disabled", text="Wird abgebrochen ...")

    def _prompt_damp_setup(self, *, resume_pipeline: bool = False):
        if self.damp_setup_busy:
            return
        from core.damp_manager import damp_install_status
        status = damp_install_status()
        if status["installed"]:
            if resume_pipeline:
                self.after(150, self.start_pipeline)
            return
        answer = messagebox.askyesno(
            "DAMP ML-Mastering einmalig einrichten?",
            "DAMP ML ist eine zusätzliche lokale Mastering-Engine. Sie verwendet ein vortrainiertes Klangqualitätsmodell, um EQ-, Dynamik- und Limiter-Einstellungen zu bewerten und zu optimieren. Sie erzeugt keine neuen musikalischen Inhalte.\n\n"
            "Der Download kommt aus dem offiziellen DAMP-GitHub-Release. MusicRipper prüft die SHA-256-Prüfsumme, entpackt die Windows-x64-Dateien in deinen Modellordner und testet den Start. Danach läuft DAMP offline; Songs werden nicht hochgeladen.\n\n"
            "Lizenz: AGPL-3.0 (separates externes Programm). DAMP ML arbeitet CPU-basiert und kann je nach Song deutlich langsamer sein als DSP.\n\n"
            "Möchtest du das einmalige DAMP-Paket jetzt herunterladen und einrichten?",
        )
        if answer:
            self._start_damp_setup(resume_pipeline=resume_pipeline)
        else:
            self._set_status("DAMP ML wurde nicht heruntergeladen. SonicMaster oder DSP bleiben auswählbar.")

    def _start_damp_setup(self, *, resume_pipeline: bool):
        if self.damp_setup_busy:
            return
        self.damp_setup_busy = True
        self.damp_setup_resume_pipeline = bool(resume_pipeline)
        window = ctk.CTkToplevel(self)
        self.damp_setup_window = window
        window.title("MusicRipper – DAMP ML wird eingerichtet")
        window.geometry("690x470")
        window.minsize(640, 440)
        window.resizable(True, True)
        window.configure(fg_color=BG)
        # Do not mark the progress Toplevel as transient: Windows may hide it
        # from the taskbar and make minimizing/restoring unreliable.
        window.protocol("WM_DELETE_WINDOW", window.iconify)
        Label(window, text="DAMP ML-MASTERING WIRD EINGERICHTET", text_color=TEXT,
                     font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", padx=24, pady=(22, 8))
        Label(
            window,
            text=(
                "MusicRipper richtet jetzt die zusätzliche Mastering-Engine ein.\n"
                "1. Offizielle Version prüfen.\n"
                "2. Windows-Datei herunterladen und SHA-256-Prüfsumme vergleichen.\n"
                "3. Dateien im zentralen Ordner Mastering\\DAMP entpacken.\n"
                "4. Programmstart und ML-Soundqualitäts-Cache prüfen."
            ), text_color=MUTED, wraplength=630, justify="left",
        ).pack(anchor="w", padx=24, pady=(0, 14))
        info = ctk.CTkFrame(window, fg_color=PANEL, corner_radius=10)
        info.pack(fill="x", padx=20, pady=(0, 14))
        Label(
            info, text="Wichtig für dich", text_color=CYAN,
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(10, 2))
        Label(
            info,
            text="Das dauert je nach Internetverbindung und Festplatte. Das Fenster darf minimiert werden. Bereits vorhandene SonicMaster-, Demucs-, Whisper- und MuScriptor-Modelle werden nicht verändert.",
            text_color=TEXT, wraplength=620, justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 12))
        self.damp_setup_label = Label(window, text="Prüfe die offizielle DAMP-Version ...",
                                             text_color=MUTED, wraplength=630, justify="left")
        self.damp_setup_label.pack(anchor="w", padx=24, pady=(0, 8))
        self.damp_setup_progress = ctk.CTkProgressBar(window, mode="indeterminate", height=12)
        self.damp_setup_progress.pack(fill="x", padx=24, pady=(0, 14))
        self.damp_setup_progress.start()
        footer = ctk.CTkFrame(window, fg_color="transparent")
        footer.pack(fill="x", padx=24, pady=(0, 18))
        Label(footer, text="Nach erfolgreicher Einrichtung offline nutzbar · AGPL-3.0",
                     text_color=GREEN, wraplength=440, justify="left").pack(side="left", anchor="w")
        ctk.CTkButton(footer, text="Minimieren", width=105, fg_color=PANEL_ALT,
                      command=window.iconify).pack(side="right")
        window.lift()
        try:
            window.attributes("-topmost", True)
            window.after(700, lambda: window.attributes("-topmost", False) if window.winfo_exists() else None)
        except Exception:
            pass

        def worker():
            try:
                from core.damp_manager import install_damp
                def report(message: str):
                    text_value = str(message)
                    if text_value.startswith("DOWNLOAD_PROGRESS|"):
                        parts = text_value.split("|", 2)
                        try:
                            percent = max(0, min(100, int(parts[1])))
                        except (IndexError, ValueError):
                            percent = 0
                        detail = parts[2] if len(parts) > 2 else "DAMP-Datei wird geladen ..."
                        self.events.put(("damp_setup_progress", percent, detail))
                    else:
                        self.events.put(("damp_setup_status", text_value))
                root = install_damp(status_callback=report)
                self.events.put(("damp_setup_done", True, f"DAMP ML wurde eingerichtet: {root}"))
            except Exception as exc:
                self.events.put(("damp_setup_done", False, f"{type(exc).__name__}: {exc}"))

        threading.Thread(target=worker, name="MusicRipper-DAMP-Setup", daemon=True).start()

    def _install_catalog_model(self, model_id: str, model=None, *, token: str | None = None):
        """Offer an explicit one-click install for a missing local catalogue item."""
        if self.busy:
            messagebox.showwarning("Modellinstallation", "Bitte zuerst die laufende Verarbeitung beenden.")
            return
        if model_id == "sonicmaster":
            self._prompt_sonicmaster_setup(resume_pipeline=False)
            return
        if model_id == "damp_ml":
            self._prompt_damp_setup(resume_pipeline=False)
            return
        if model_id.startswith("muscriptor:"):
            size = model_id.split(":", 1)[1]
            self._prompt_partitur_setup(size, resume_pipeline=False)
            return
        if model_id.startswith("qwen3-asr:") and importlib.util.find_spec("qwen_asr") is None:
            self._prompt_qwen_setup(resume_download_model=model_id)
            return
        if self.catalog_model_download_busy:
            messagebox.showinfo("Modellinstallation", "Ein Modelldownload läuft bereits.")
            return

        if model is None:
            model = next((item for item in get_model_catalog() if item.model_id == model_id), None)
        if model is None:
            messagebox.showerror("Modellinstallation", f"Unbekanntes Modell: {model_id}")
            return
        size_note = f"\n\nErkannte lokale Größe: {model.size_label}" if model.size_bytes else ""
        license_note = f"\n\n{model.license_note}" if model.license_note else ""
        answer = messagebox.askyesno(
            "Fehlendes Modell herunterladen?",
            f"{model.name} ist lokal nicht vollständig vorhanden.\n\n"
            "MusicRipper lädt nur dieses ausgewählte Modell in den zentralen Modellordner. "
            "Vorhandene Modelle werden nicht überschrieben." + size_note + license_note +
            "\n\nMöchtest du den Download jetzt starten?",
        )
        if not answer:
            return

        self.catalog_model_download_busy = True
        self.catalog_model_download_cancel_event = threading.Event()
        self._show_catalog_model_download_window(model.name)
        try:
            self.resource_text.configure(text=f"Download wird vorbereitet: {model.name} ...")
        except Exception:
            pass
        self._set_status(f"Lade Modell: {model.name}")

        def worker():
            try:
                from core.model_downloads import download_catalog_model
                target = download_catalog_model(
                    model_id,
                    status_callback=lambda message: self.events.put(("catalog_model_download_status", message)),
                    token=token,
                    cancel_event=self.catalog_model_download_cancel_event,
                )
                self.events.put(("catalog_model_download_done", model_id, True, str(target or "Download abgeschlossen")))
            except Exception as exc:
                self.events.put(("catalog_model_download_done", model_id, False, f"{type(exc).__name__}: {exc}"))

        threading.Thread(target=worker, name=f"MusicRipper-Download-{model_id.replace(':', '-')}", daemon=True).start()

    def _apply_model_root_environment(self, root: Path):
        """Point model downloads/caches to the folder selected by this user.

        The Hugging Face login token remains in its app-specific private data
        location; only model/cache payloads follow the configurable model root.
        """
        target = Path(root).expanduser().resolve()
        hub_cache = target / "HuggingFace" / "hub"
        hub_cache.mkdir(parents=True, exist_ok=True)
        os.environ["HF_HUB_CACHE"] = str(hub_cache)
        os.environ["HUGGINGFACE_HUB_CACHE"] = str(hub_cache)

    def _update_model_root_label(self):
        for label in list(getattr(self, "_model_root_labels", [])):
            try:
                if label.winfo_exists():
                    label.configure(text=str(self.model_root))
            except Exception:
                pass

    def _choose_model_folder(self):
        if self.busy:
            messagebox.showwarning("KI-Modellordner", "Während einer laufenden Verarbeitung kann der Modellordner nicht geändert werden.")
            return
        chosen = filedialog.askdirectory(
            title="Zentralen KI-Modellordner auswählen",
            initialdir=str(self.model_root if self.model_root.exists() else self.model_root.parent),
            mustexist=True,
        )
        if not chosen:
            return
        try:
            self.worker_manager.unload_now()
        except Exception:
            pass
        from core.model_paths import validate_model_root
        try:
            self.model_root = validate_model_root(chosen)
        except Exception as exc:
            messagebox.showerror("KI-Modellordner", f"Der ausgewählte Ordner kann nicht verwendet werden:\n\n{exc}")
            return
        self._apply_model_root_environment(self.model_root)
        settings = _read_settings()
        settings["model_folder"] = str(self.model_root)
        _write_settings(settings)
        self._update_model_root_label()
        self._set_status(f"Zentraler KI-Modellordner gespeichert: {self.model_root}")
        messagebox.showinfo(
            "KI-Modellordner geändert",
            "Der neue Ordner ist gespeichert. Vorhandene Dateien wurden nicht verschoben. "
            "Klicke auf 'Modelle einlesen', um Modelle und Unterordner zu registrieren.",
        )
        self._refresh_model_inventory()

    def _scan_local_models(self):
        if self.busy:
            messagebox.showwarning("Modelle einlesen", "Bitte die laufende Verarbeitung zuerst beenden.")
            return
        for button in list(getattr(self, "_model_scan_buttons", [])):
            try:
                if button.winfo_exists():
                    button.configure(state="disabled", text="Suche Modelle ...")
            except Exception:
                pass
        root = Path(self.model_root)
        self._set_status(f"Durchsuche Modellordner und Unterordner: {root}")

        def scan():
            try:
                from core.local_model_import import register_discovered_models
                found = register_discovered_models(root)
                self.events.put(("local_models_scan_done", found, None))
            except Exception as exc:
                self.events.put(("local_models_scan_done", {}, str(exc)))

        threading.Thread(target=scan, name="MusicRipper-LocalModelScan", daemon=True).start()

    def _check_model_worker_idle(self):
        try:
            if self.worker_manager.unload_if_idle():
                self.events.put(("model_unloaded",))
                self.events.put(("status", "KI-Worker nach Leerlauf beendet; Speicher freigegeben."))
        except Exception:
            pass
        try:
            if self.winfo_exists():
                self.after(5000, self._check_model_worker_idle)
        except Exception:
            pass

    def _on_close(self):
        if self.busy:
            self.cancel_event.set()
            self.pause_event.set()
            if self.worker_thread is not None:
                self.worker_thread.join(timeout=2.0)
        try:
            self.worker_manager.shutdown(force=self.busy)
        finally:
            self.destroy()

    def _page_settings(self):
        panel = self._panel(self.page_host, "AUSGABEORDNER",
                            "Der gewählte Ordner bleibt nach einem Neustart gespeichert.")
        panel.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.output_label = Label(panel, text=str(self.output_root),
                                         text_color=TEXT, wraplength=900, justify="left")
        self.output_label.pack(anchor="w", padx=18, pady=(4, 10))
        ctk.CTkButton(panel, text="Ausgabeordner auswählen", fg_color=BLUE,
                      command=self.choose_output_folder).pack(anchor="w", padx=18, pady=(0, 16))

        model_panel = self._panel(
            self.page_host, "ZENTRALER KI-MODELLORDNER",
            "Hier speichert MusicRipper seine lokalen KI-Modelle. Du kannst auch bereits vorhandene Modellordner auswählen und anschließend rekursiv einlesen.",
        )
        model_panel.grid(row=1, column=0, sticky="ew", pady=12)
        model_root_label = Label(model_panel, text=str(self.model_root), text_color=TEXT,
                                        wraplength=900, justify="left", anchor="w")
        model_root_label.pack(fill="x", padx=18, pady=(2, 10))
        self._model_root_labels.append(model_root_label)
        model_buttons = ctk.CTkFrame(model_panel, fg_color="transparent")
        model_buttons.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkButton(model_buttons, text="KI-Modellordner auswählen", fg_color=PANEL_ALT,
                      command=self._choose_model_folder).pack(side="left", padx=(0, 8))
        model_scan_button = ctk.CTkButton(model_buttons, text="Modelle einlesen", fg_color=BLUE,
                                          command=self._scan_local_models)
        model_scan_button.pack(side="left")
        self._model_scan_buttons.append(model_scan_button)

        processing = self._panel(self.page_host, "VERARBEITUNG",
                                 "Allgemeine Optionen für alle Songs. Änderungen gelten ab dem nächsten Lauf.")
        processing.grid(row=3, column=0, sticky="ew", pady=12)
        self.normalize_var = ctk.BooleanVar(value=self.normalize_input)
        ctk.CTkCheckBox(processing, text="Eingangspegel vor Analyse/KI auf −16 LUFS angleichen (empfohlen)",
                        variable=self.normalize_var, command=self._on_normalize_toggle, text_color=TEXT,
                        fg_color=BLUE, hover_color=BLUE_HOVER).pack(anchor="w", padx=18, pady=(2, 4))
        Label(processing, text="Aus: Stems und Analyse arbeiten mit dem Originalpegel der Datei. Das Mastering verwendet immer eine unnormalisierte Kopie.",
              text_color=MUTED, wraplength=850, justify="left").pack(anchor="w", padx=18, pady=(0, 10))
        self.settings_report_var = ctk.BooleanVar(value=self.create_song_report)
        ctk.CTkCheckBox(processing, text="Songblatt (HTML + Markdown) pro Song erstellen",
                        variable=self.settings_report_var, text_color=TEXT, fg_color=BLUE, hover_color=BLUE_HOVER,
                        command=lambda: self._set_report_option(bool(self.settings_report_var.get()))
                        ).pack(anchor="w", padx=18, pady=(0, 16))

        diagnose = self._panel(self.page_host, "DIAGNOSE UND SUPPORT",
                               "Bei Problemen: Diagnosepaket erstellen und mit einer Fehlerbeschreibung weitergeben. Zugangsdaten wie Hugging-Face-Token werden nicht aufgenommen; Audiodateien sind nie enthalten.")
        diagnose.grid(row=4, column=0, sticky="ew", pady=12)
        diag_row = ctk.CTkFrame(diagnose, fg_color="transparent")
        diag_row.pack(fill="x", padx=18, pady=(0, 16))
        button(diag_row, "Diagnosepaket erstellen …", self.export_diagnostics_dialog, kind="primary", width=230).pack(side="left", padx=(0, 8))
        button(diag_row, "Protokollordner öffnen", lambda: self._open_in_file_manager(log_dir()), width=200).pack(side="left")

        panel2 = self._panel(self.page_host, "DATEN UND PRIVATSPHÄRE",
                             "Audioanalyse, Stem-Trennung, MIDI-Erkennung und Transkription laufen lokal. Nur der erstmalige Download eines noch fehlenden Modells benötigt Internet.")
        panel2.grid(row=5, column=0, sticky="ew", pady=12)
        Label(panel2, text="Die Audiodateien werden nicht an einen Cloud-Dienst gesendet. Fehlende Modellgewichte werden nur nach deiner Bestätigung heruntergeladen und danach lokal verwendet.",
                     text_color=GREEN, wraplength=900, justify="left").pack(anchor="w", padx=18, pady=(0, 16))

    def _render_queue(self):
        if not hasattr(self, "queue_frame") or not self.queue_frame.winfo_exists():
            return
        for child in self.queue_frame.winfo_children():
            child.destroy()
        self.queue_rows.clear()
        self.queue_meta_labels = {}
        self.queue_open_buttons = {}
        if not self.queue_files:
            Label(self.queue_frame, text="Noch keine Dateien hinzugefügt – ziehe Songs in das Fenster oder nutze die Buttons oben.",
                  text_color=MUTED, font=ctk.CTkFont(size=13)).pack(anchor="w", padx=8, pady=12)
            self._refresh_dashboard_stats()
            return
        last = len(self.queue_files) - 1
        for index, path in enumerate(self.queue_files):
            key = str(path)
            row = ctk.CTkFrame(self.queue_frame, fg_color=PANEL_ALT, corner_radius=10)
            row.pack(fill="x", pady=3)
            row.grid_columnconfigure(1, weight=1)
            Label(row, text=f"{index + 1:02d}", width=38, text_color=CYAN,
                  font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, rowspan=2, padx=(10, 4), pady=8)
            Label(row, text=path.name, text_color=TEXT, anchor="w",
                  font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=1, sticky="ew", padx=8, pady=(8, 0))
            meta = Label(row, text=self._queue_meta_text(path), text_color=MUTED, anchor="w",
                         font=ctk.CTkFont(size=11))
            meta.grid(row=1, column=1, sticky="ew", padx=8, pady=(0, 8))
            self.queue_meta_labels[key] = meta
            status = Label(row, text="Wartet", text_color=MUTED, width=120, height=26, corner_radius=8,
                           fg_color=PANEL, font=ctk.CTkFont(size=12, weight="bold"))
            status.grid(row=0, column=2, rowspan=2, padx=6)
            controls = ctk.CTkFrame(row, fg_color="transparent")
            controls.grid(row=0, column=3, rowspan=2, padx=(2, 8))
            up = button(controls, "▲", lambda p=path: self.move_file(p, -1), kind="ghost", width=30, height=28, size=11,
                        state="normal" if index > 0 else "disabled")
            up.pack(side="left")
            down = button(controls, "▼", lambda p=path: self.move_file(p, +1), kind="ghost", width=30, height=28, size=11,
                          state="normal" if index < last else "disabled")
            down.pack(side="left")
            opener = button(controls, "📂", lambda k=key: self.open_song_folder(k), kind="ghost", width=32, height=28,
                            size=13, state="normal" if key in self.last_song_dirs else "disabled")
            opener.pack(side="left")
            button(controls, "×", lambda p=path: self.remove_file(p), kind="ghost", width=30, height=28, size=15,
                   hover_color=DANGER_SOFT_HOVER).pack(side="left")
            self.queue_open_buttons[key] = opener
            self.queue_rows[key] = (status, status)
        self._refresh_dashboard_stats()
        self._schedule_wrap_update()

    def _queue_meta_text(self, path: Path) -> str:
        info = self.queue_meta.get(str(path), {})
        parts = [path.suffix.lstrip(".").upper() or "?"]
        size = info.get("size")
        if size is not None:
            parts.append(f"{size / 1_048_576:.1f} MB")
        if "duration" in info:
            parts.append(format_duration(info.get("duration")))
        return "  ·  ".join(parts)

    def _probe_queue_meta(self, path: Path):
        """Größe und Laufzeit im Hintergrund bestimmen (höchstens 3 parallele FFmpeg-Aufrufe)."""
        def worker():
            with self._probe_slots:
                try:
                    size = path.stat().st_size
                except OSError:
                    size = None
                try:
                    from core.audio_io import probe_duration_seconds   # erst im Thread: soundfile nicht beim Start laden
                    duration = probe_duration_seconds(path)
                except Exception:
                    duration = None
            self.events.put(("queue_meta", str(path), {"size": size, "duration": duration}))
        threading.Thread(target=worker, name="MusicRipper-Probe", daemon=True).start()

    def move_file(self, path: Path, delta: int):
        if self.busy or path not in self.queue_files:
            return
        index = self.queue_files.index(path)
        target = index + delta
        if 0 <= target < len(self.queue_files):
            self.queue_files[index], self.queue_files[target] = self.queue_files[target], self.queue_files[index]
            self._render_queue()

    @staticmethod
    def _open_in_file_manager(path: str | Path) -> bool:
        target = str(path)
        try:
            if sys.platform.startswith("win"):
                os.startfile(target)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", target])
            else:
                subprocess.Popen(["xdg-open", target])
            return True
        except Exception:
            log_exception(f"Ordner konnte nicht geöffnet werden: {target}")
            return False

    def open_song_folder(self, source_key: str):
        folder = self.last_song_dirs.get(source_key)
        if folder and Path(folder).exists():
            self._open_in_file_manager(folder)
        else:
            self._set_status("Für diesen Song gibt es noch keinen Ergebnisordner.")

    def open_output_folder(self):
        self.output_root.mkdir(parents=True, exist_ok=True)
        self._open_in_file_manager(self.output_root)

    def _refresh_dashboard_stats(self):
        tiles = self.dashboard_tiles
        if not tiles:
            return
        try:
            enabled = sum(1 for value in self.task_selection.values() if value)
            free_text = "–"
            probe = self.output_root
            while not probe.exists() and probe != probe.parent:
                probe = probe.parent
            try:
                free_text = f"{shutil.disk_usage(probe).free / 1_073_741_824:.0f} GB"
            except OSError:
                pass
            values = {"queue": f"{len(self.queue_files)} / {MAX_QUEUE_FILES}", "steps": f"{enabled} von {len(TASK_DEFS)}",
                      "output": self.output_root.name or str(self.output_root), "disk": free_text}
            for key, text in values.items():
                widget = tiles.get(key)
                if widget is not None and widget.winfo_exists():
                    widget.configure(text=text)
        except Exception:
            pass

    def _apply_preset(self, name: str):
        if self.busy or name not in PRESETS:
            return
        tasks, stem_mode = PRESETS[name]
        for key in self.task_selection:
            self.task_selection[key] = key in tasks
            variable = self.task_vars.get(key)
            if variable is not None:
                variable.set(key in tasks)
            card = self.task_cards.get(key)
            if card is not None:
                card.refresh()
        if stem_mode and "stems" in tasks:
            labels = {"instrumental": "Instrumental", "vocals": "Nur Gesang", "vocals_instrumental": "Gesang + Instrumental",
                      "all_stems": "Alle Stems", "custom": "Eigene Auswahl"}
            if hasattr(self, "stem_output_mode_var"):
                self.stem_output_mode_var.set(labels[stem_mode])
                self._on_stem_output_mode_change(stem_mode, labels[stem_mode])
            else:
                self.stem_output_mode = stem_mode
                self._save_mastering_settings()
        self._refresh_dashboard_stats()
        self._set_status(f"Schnellauswahl „{name}“ angewendet.")

    def _on_dashboard_options_changed(self):
        self._set_report_option(bool(self.report_var.get()))
        self.open_output_when_done = bool(self.open_done_var.get())
        self._save_mastering_settings()

    def _schedule_wrap_update(self):
        """Textumbrüche an die verfügbare Breite anpassen (entprellt) – verhindert abgeschnittene Texte bei kleinem Fenster."""
        if self._wrap_after_id is not None:
            return
        try:
            self._wrap_after_id = self.after(120, self._apply_wrap_update)
        except Exception:
            self._wrap_after_id = None

    def _apply_wrap_update(self):
        self._wrap_after_id = None
        try:
            width = int(self.page_host.winfo_width())
        except Exception:
            return
        if width < 300:
            return
        available = width - 110          # Karten-Innenabstand + Scrollbalken
        frame = self._active_page_frame
        if frame is None:
            return
        for widget in iter_widgets(frame):
            if isinstance(widget, Label):
                widget.fit_wrap(available)

    def _enable_drop(self):
        if not DND_AVAILABLE:
            if hasattr(self, "drop_hint"):
                self.drop_hint.configure(text="Mehrfachauswahl verfügbar – Drag & Drop optional")
            return
        try:
            TkinterDnD._require(self)
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            log_exception("Drag & Drop konnte nicht aktiviert werden")

    def _on_drop(self, event):
        try:
            paths = [Path(p) for p in self.tk.splitlist(event.data)]
            self._add_paths(paths)
        except Exception as exc:
            self.events.put(("status", f"Drag & Drop konnte nicht gelesen werden: {exc}"))

    @staticmethod
    def _expand_paths(paths):
        """Ordner rekursiv durchsuchen; nur unterstützte Dateien behalten (stabil sortiert)."""
        found = []
        for raw in paths:
            path = Path(raw).expanduser()
            if path.is_dir():
                try:
                    found.extend(sorted((p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED),
                                        key=lambda item: str(item).lower()))
                except OSError:
                    continue
            elif path.is_file() and path.suffix.lower() in SUPPORTED:
                found.append(path)
        return found

    def add_files(self):
        patterns = " ".join(f"*{ext}" for ext in sorted(SUPPORTED))
        selected = filedialog.askopenfilenames(
            title="Audio- und Videodateien auswählen",
            filetypes=[("Audio- und Videodateien", patterns),
                       ("Alle Dateien", "*.*")]
        )
        if selected:
            self._add_paths([Path(p) for p in selected])

    def add_folder(self):
        folder = filedialog.askdirectory(title="Ordner mit Audiodateien auswählen (Unterordner werden eingelesen)")
        if folder:
            self._add_paths([Path(folder)])

    def _add_paths(self, paths):
        if self.busy:
            self._set_status("Während der Verarbeitung können keine Dateien hinzugefügt werden.")
            return
        existing = {p.resolve() for p in self.queue_files}
        added = skipped = 0
        for candidate in self._expand_paths(paths):
            resolved = candidate.resolve()
            if resolved in existing:
                continue
            if len(self.queue_files) >= MAX_QUEUE_FILES:
                messagebox.showwarning("MusicRipper", f"Die Warteschlange ist auf {MAX_QUEUE_FILES} Songs begrenzt.")
                break
            self.queue_files.append(candidate)
            existing.add(resolved)
            added += 1
            self._probe_queue_meta(candidate)
        for raw in paths:
            raw = Path(raw)
            if raw.is_file() and raw.suffix.lower() not in SUPPORTED:
                skipped += 1
        self._render_queue()
        note = f" {skipped} Datei(en) mit nicht unterstütztem Format ignoriert." if skipped else ""
        self._set_status(f"{added} Datei(en) hinzugefügt. {len(self.queue_files)}/{MAX_QUEUE_FILES} in der Warteschlange.{note}")

    def remove_file(self, path: Path):
        if self.busy:
            return
        self.queue_files = [p for p in self.queue_files if p != path]
        self._render_queue()

    def clear_queue(self):
        if self.busy:
            return
        self.queue_files.clear()
        self._render_queue()

    def _ask_output_folder_first_run(self):
        if not self.needs_output_folder_selection:
            return
        chosen = filedialog.askdirectory(
            title="MusicRipper – Ausgabeordner für Ergebnisse festlegen",
            initialdir=str(self.output_root.parent),
            mustexist=False,
        )
        if chosen:
            self.output_root = Path(chosen).expanduser()
        self.output_root.mkdir(parents=True, exist_ok=True)
        settings = _read_settings()
        settings["output_folder"] = str(self.output_root)
        _write_settings(settings)
        self.needs_output_folder_selection = False
        for name in ("output_label", "dashboard_output_label"):
            widget = getattr(self, name, None)
            try:
                if widget is not None and widget.winfo_exists():
                    widget.configure(text=str(self.output_root))
            except Exception:
                pass
        self._set_status(f"Ausgabeordner gespeichert: {self.output_root}")

    def choose_output_folder(self):
        chosen = filedialog.askdirectory(title="Ausgabeordner auswählen",
                                         initialdir=str(self.output_root))
        if chosen:
            self.output_root = Path(chosen)
            settings = _read_settings()
            settings["output_folder"] = str(self.output_root)
            _write_settings(settings)
            if hasattr(self, "output_label") and self.output_label.winfo_exists():
                self.output_label.configure(text=str(self.output_root))
            if hasattr(self, "dashboard_output_label") and self.dashboard_output_label.winfo_exists():
                self.dashboard_output_label.configure(text=f"Ausgabe: {self.output_root}")
            self._refresh_dashboard_stats()
            self._set_status(f"Ausgabeordner gespeichert: {self.output_root}")

    def _render_hardware_summary(self):
        if not self.hardware_profile:
            return
        data = self.hardware_profile
        lines = [
            f"CPU: {data.get('cpu_name', 'Unbekannt')}   |   Kerne: {data.get('logical_cores', '?')}",
            f"RAM: {data.get('ram_gb', '?')} GB   |   GPU: {', '.join(data.get('gpu_names', [])) or 'Nicht erkannt'}",
            f"ONNX-Provider: {', '.join(data.get('onnx_providers', [])) or 'Nicht verfügbar'}",
            f"GPU-Provider verfügbar: {'Ja' if data.get('gpu_acceleration') else 'Nein – CPU'}   |   ONNX bevorzugt: {data.get('preferred_provider', 'CPUExecutionProvider')}",
            f"Demucs Empfohlen-Modus: {data.get('recommended_demucs_provider', 'cpu')} (im Stem-Bereich änderbar)",
            f"Qualitätsempfehlung: Demucs {data.get('recommended_demucs_model', 'htdemucs_ft')}   |   Whisper {data.get('recommended_whisper_model', '?')}",
            f"Leistungsklasse: {data.get('performance_tier', '?')}",
        ]
        for attr in ("hardware_text", "dashboard_hardware_text"):
            widget = getattr(self, attr, None)
            if widget is not None:
                try:
                    if widget.winfo_exists():
                        widget.configure(state="normal")
                        widget.delete("1.0", "end")
                        widget.insert("end", "\n".join(lines))
                        widget.configure(state="disabled")
                except Exception:
                    pass

    def _refresh_hardware(self):
        def worker():
            try:
                from core.hardware import detect_hardware
                profile = detect_hardware()
                self.events.put(("hardware", profile.to_dict()))
            except Exception as exc:
                self.events.put(("status", f"Hardware-Erkennung fehlgeschlagen: {exc}"))
        threading.Thread(target=worker, daemon=True).start()

    def _set_status(self, text: str):
        self.footer_status.configure(text=text)
        self.global_status.configure(text="IN ARBEIT" if self.busy else "BEREIT",
                                     text_color=ORANGE if self.busy else GREEN)

    def _open_pipeline_progress_window(self, *, total_songs: int, task_labels: list[str]):
        """Show the current processing step, per-song status, live log and real progress."""
        self.pipeline_started_at = time.monotonic()
        self.pipeline_units_done = 0
        self.pipeline_units_total = 0
        current = getattr(self, "pipeline_detail_window", None)
        if current is not None:
            try:
                if current.winfo_exists():
                    # Zweiter Lauf bei noch geöffnetem Fenster: Zähler, Balken, Protokoll und Uhr
                    # zurücksetzen (früher blieben alte Werte stehen und die Uhr lief nicht mehr).
                    self._reset_pipeline_progress_state(total_songs, task_labels)
                    current.deiconify()
                    current.lift()
                    return
            except Exception:
                log_exception("Fortschrittsfenster konnte nicht zurückgesetzt werden")

        window = ctk.CTkToplevel(self)
        self.pipeline_detail_window = window
        window.title(f"MusicRipper {APP_VERSION} – Verarbeitungsfortschritt")
        window.geometry("790x610")
        window.minsize(700, 520)
        window.configure(fg_color=BG)
        # Do not mark the progress Toplevel as transient: Windows may hide it
        # from the taskbar and make minimizing/restoring unreliable.
        window.protocol("WM_DELETE_WINDOW", window.iconify)
        # Avoid topmost/transient ownership which can interfere with normal
        # Windows taskbar minimization. This is a regular, independent window.
        try:
            window.attributes("-topmost", False)
        except Exception:
            pass
        window.grid_columnconfigure(0, weight=1)
        window.grid_rowconfigure(5, weight=1)

        Label(
            window, text="MUSICRIPPER VERARBEITET DEINE SONGS", text_color=TEXT,
            font=ctk.CTkFont(size=21, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=24, pady=(20, 5))
        Label(
            window,
            text=f"{total_songs} Song(s) · Geplante Schritte: {', '.join(task_labels) or 'Vorbereitung'}",
            text_color=MUTED, wraplength=730, justify="left",
        ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 12))

        status_card = ctk.CTkFrame(window, fg_color=PANEL, corner_radius=12,
                                   border_width=1, border_color=BORDER)
        status_card.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        status_card.grid_columnconfigure(0, weight=1)
        Label(status_card, text="AKTUELLER SCHRITT", text_color=CYAN,
                     font=ctk.CTkFont(size=11, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=16, pady=(12, 2))
        self.pipeline_detail_current = Label(
            status_card, text="Vorbereitung wird gestartet ...", text_color=TEXT,
            font=ctk.CTkFont(size=14, weight="bold"), wraplength=700, justify="left",
        )
        self.pipeline_detail_current.grid(row=1, column=0, sticky="w", padx=16, pady=(0, 2))
        self.pipeline_detail_subtitle = Label(
            status_card, text="MusicRipper arbeitet lokal. Größere KI-Modelle werden phasenweise geladen und wieder freigegeben.",
            text_color=MUTED, wraplength=700, justify="left",
        )
        self.pipeline_detail_subtitle.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 10))
        progress_row = ctk.CTkFrame(status_card, fg_color="transparent")
        progress_row.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 12))
        progress_row.grid_columnconfigure(0, weight=1)
        self.pipeline_detail_progress = ctk.CTkProgressBar(
            progress_row, height=12, progress_color=CYAN, fg_color="#25364A"
        )
        self.pipeline_detail_progress.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.pipeline_detail_progress.set(0)
        self.pipeline_detail_percent = Label(
            progress_row, text="0 %", width=52, text_color=TEXT,
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self.pipeline_detail_percent.grid(row=0, column=1, sticky="e")

        phase_progress_row = ctk.CTkFrame(status_card, fg_color="transparent")
        phase_progress_row.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 12))
        phase_progress_row.grid_columnconfigure(0, weight=1)
        self.pipeline_detail_phase_progress = ctk.CTkProgressBar(
            phase_progress_row, height=8, progress_color=BLUE, fg_color="#25364A"
        )
        self.pipeline_detail_phase_progress.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.pipeline_detail_phase_progress.set(0)
        self.pipeline_detail_phase_percent = Label(
            phase_progress_row, text="Phase 0 %", width=82, text_color=MUTED,
            font=ctk.CTkFont(size=11, weight="bold"),
        )
        self.pipeline_detail_phase_percent.grid(row=0, column=1, sticky="e")

        self.pipeline_detail_elapsed = Label(
            window, text="Verstrichene Zeit: 00:00", text_color=MUTED,
            font=ctk.CTkFont(size=11, weight="bold"),
        )
        self.pipeline_detail_elapsed.grid(row=3, column=0, sticky="w", padx=24, pady=(0, 7))
        Label(window, text="DETAILLIERTES EREIGNISPROTOKOLL", text_color=CYAN,
                     font=ctk.CTkFont(size=11, weight="bold")).grid(
            row=4, column=0, sticky="w", padx=24, pady=(0, 5))
        self.pipeline_detail_log = ctk.CTkTextbox(
            window, height=250, fg_color="#0D1622", text_color="#DCE7F2",
            font=ctk.CTkFont(size=11, family="Consolas"), wrap="word",
        )
        self.pipeline_detail_log.grid(row=5, column=0, sticky="nsew", padx=18, pady=(0, 10))
        self.pipeline_detail_lines = []
        self.pipeline_detail_started_at = time.monotonic()
        self._append_pipeline_progress_log("Verarbeitung vorbereitet. Das Original bleibt unverändert.")
        footer = ctk.CTkFrame(window, fg_color="transparent")
        footer.grid(row=6, column=0, sticky="ew", padx=18, pady=(0, 16))
        self.pipeline_detail_footer = footer
        self.pipeline_open_button = None
        Label(
            footer,
            text="Oben: Gesamtfortschritt. Unten: Fortschritt der aktuellen Phase. Das Protokoll zeigt live, was MusicRipper gerade macht. Du kannst dieses Fenster minimieren.",
            text_color=GREEN, wraplength=500, justify="left",
        ).pack(side="left", anchor="w")
        button(footer, "Minimieren", window.iconify, width=110, height=34).pack(side="right")
        window.update_idletasks()
        window.lift()
        self._schedule_pipeline_elapsed_update()

    def _reset_pipeline_progress_state(self, total_songs: int, task_labels: list[str]):
        for name in ("pipeline_detail_progress", "pipeline_detail_phase_progress"):
            bar = getattr(self, name, None)
            if bar is not None and bar.winfo_exists():
                bar.set(0)
        for name, text in (("pipeline_detail_percent", "0 %"), ("pipeline_detail_phase_percent", "Phase 0 %"),
                           ("pipeline_detail_current", "Vorbereitung wird gestartet ..."),
                           ("pipeline_detail_elapsed", "Verstrichene Zeit: 00:00")):
            label = getattr(self, name, None)
            if label is not None and label.winfo_exists():
                label.configure(text=text)
        button_ = getattr(self, "pipeline_open_button", None)
        if button_ is not None:
            try:
                button_.destroy()
            except Exception:
                pass
            self.pipeline_open_button = None
        self.pipeline_detail_lines = []
        self.pipeline_detail_started_at = time.monotonic()
        self._append_pipeline_progress_log(
            f"Neue Verarbeitung: {total_songs} Song(s) · {', '.join(task_labels) or 'Vorbereitung'}")
        self._schedule_pipeline_elapsed_update()

    def _show_pipeline_progress_details(self):
        window = getattr(self, "pipeline_detail_window", None)
        if window is not None:
            try:
                if window.winfo_exists():
                    window.deiconify()
                    window.lift()
                    return
            except Exception:
                self.pipeline_detail_window = None
        if self.busy:
            self._open_pipeline_progress_window(
                total_songs=len(getattr(self, "queue_files", [])), task_labels=["Laufende Verarbeitung"]
            )
        else:
            messagebox.showinfo("Verarbeitungsdetails", "Aktuell läuft keine Verarbeitung. Starte zuerst einen Auftrag im Dashboard.")

    def _append_pipeline_progress_log(self, message: str):
        line = f"{datetime.now():%H:%M:%S}  {str(message).strip()}"
        self.pipeline_detail_lines.append(line)
        self.pipeline_detail_lines = self.pipeline_detail_lines[-180:]
        widget = getattr(self, "pipeline_detail_log", None)
        if widget is None:
            return
        try:
            if widget.winfo_exists():
                widget.configure(state="normal")
                widget.delete("1.0", "end")
                widget.insert("end", "\n".join(self.pipeline_detail_lines) + "\n")
                widget.see("end")
                widget.configure(state="disabled")
        except Exception:
            pass

    def _update_pipeline_phase_progress(self, done: int, total: int):
        percent = int(max(0, min(100, round(100 * done / max(1, total)))))
        bar = getattr(self, "pipeline_detail_phase_progress", None)
        if bar is not None:
            try:
                if bar.winfo_exists():
                    bar.set(percent / 100.0)
            except Exception:
                pass
        label = getattr(self, "pipeline_detail_phase_percent", None)
        if label is not None:
            try:
                if label.winfo_exists():
                    label.configure(text=f"Phase {percent} %")
            except Exception:
                pass

    def _update_pipeline_progress(self, done: int, total: int):
        self.pipeline_units_done, self.pipeline_units_total = done, total
        percent = int(max(0, min(100, round(100 * done / max(1, total)))))
        bar = getattr(self, "pipeline_detail_progress", None)
        if bar is not None:
            try:
                if bar.winfo_exists():
                    bar.set(percent / 100.0)
            except Exception:
                pass
        label = getattr(self, "pipeline_detail_percent", None)
        if label is not None:
            try:
                if label.winfo_exists():
                    label.configure(text=f"{percent} %")
            except Exception:
                pass
        subtitle = getattr(self, "pipeline_detail_subtitle", None)
        if subtitle is not None:
            try:
                if subtitle.winfo_exists():
                    phase_text = getattr(self, "pipeline_detail_phase_text", "Aktuelle Phase")
                    subtitle.configure(
                        text=f"{phase_text}\nGesamtfortschritt: {done} von {total} Song-Schritten ({percent} %). "
                             "Der Zähler wird nach jedem Song-Schritt aktualisiert."
                    )
            except Exception:
                pass

    def _schedule_pipeline_elapsed_update(self):
        try:
            if self.pipeline_detail_after_id:
                self.after_cancel(self.pipeline_detail_after_id)
        except Exception:
            pass
        self.pipeline_detail_after_id = self.after(1000, self._pipeline_elapsed_tick)

    def _pipeline_elapsed_tick(self):
        self.pipeline_detail_after_id = None
        label = getattr(self, "pipeline_detail_elapsed", None)
        start = getattr(self, "pipeline_detail_started_at", None)
        if label is not None and start is not None:
            try:
                if label.winfo_exists():
                    elapsed = max(0, int(time.monotonic() - start))
                    text = f"Verstrichene Zeit: {elapsed // 60:02d}:{elapsed % 60:02d}"
                    done, total = self.pipeline_units_done, self.pipeline_units_total
                    if 0 < done < total:
                        remaining = int(elapsed / done * (total - done))
                        text += f"   ·   Restzeit ca. {remaining // 60:02d}:{remaining % 60:02d} (grobe Schätzung)"
                    label.configure(text=text)
            except Exception:
                pass
        if self.busy:
            self._schedule_pipeline_elapsed_update()

    def _add_open_folder_button(self):
        footer = getattr(self, "pipeline_detail_footer", None)
        if footer is None or getattr(self, "pipeline_open_button", None) is not None:
            return
        try:
            if footer.winfo_exists():
                self.pipeline_open_button = button(footer, "Ergebnisordner öffnen", self.open_output_folder,
                                                   kind="primary", width=190, height=34)
                self.pipeline_open_button.pack(side="right", padx=(0, 8))
        except Exception:
            pass

    def _finish_pipeline_progress_window(self, errors: list[str], cancelled: bool):
        self._add_open_folder_button()
        try:
            if self.pipeline_detail_after_id:
                self.after_cancel(self.pipeline_detail_after_id)
        except Exception:
            pass
        self.pipeline_detail_after_id = None
        label = getattr(self, "pipeline_detail_current", None)
        if label is not None:
            try:
                if label.winfo_exists():
                    state = "Abgebrochen" if cancelled else ("Mit Fehlern abgeschlossen" if errors else "Erfolgreich abgeschlossen")
                    label.configure(text=f"{state} · {len(errors)} Fehler")
            except Exception:
                pass
        self._append_pipeline_progress_log(
            "Auftrag abgebrochen." if cancelled else
            (f"Auftrag beendet. Fehler: {len(errors)}." if errors else "Alle ausgewählten Verarbeitungsschritte erfolgreich abgeschlossen.")
        )
        window = getattr(self, "pipeline_detail_window", None)
        if window is not None:
            try:
                if window.winfo_exists():
                    window.protocol("WM_DELETE_WINDOW", window.destroy)
            except Exception:
                pass

    def _checkpoint(self):
        while not self.pause_event.wait(0.2):
            if self.cancel_event.is_set() or self.skip_event.is_set():
                return
        if self.cancel_event.is_set() or self.skip_event.is_set():
            return

    def start_pipeline(self):
        if self.busy:
            return
        if not self.queue_files:
            messagebox.showwarning("MusicRipper", "Bitte zuerst Audiodateien hinzufügen.")
            return
        tasks = [key for key, var in self.task_vars.items() if var.get()]
        manual_stem_task = "stems" in tasks
        auto_vocal_stage = "transcription" in tasks and self.transcription_auto_vocals and not manual_stem_task
        if auto_vocal_stage:
            # This is an internal prerequisite for lyrics only, not a public
            # request to export all four/six stems.
            tasks.append("stems")
        if "score" in tasks:
            # MuScriptor transcribes its own multi-instrument MIDI. Basic Pitch
            # reuses the existing MIDI step. Both need tonal/tempo metadata.
            if self.score_model == "basic_pitch" and "midi" not in tasks:
                tasks.insert(0, "midi")
            if "analysis" not in tasks:
                tasks.append("analysis")
        order = ["stems", "midi", "analysis", "score", "mastering", "transcription"]
        tasks = [key for key in order if key in tasks]
        if not tasks:
            messagebox.showwarning("MusicRipper", "Bitte mindestens einen Verarbeitungsschritt auswählen.")
            return
        if "mastering" in tasks and self.mastering_mode == "reference":
            # Vor allen Engine-/Modellprüfungen validieren, damit die Oberfläche nie gesperrt zurückbleibt.
            if not self.mastering_reference_path or not Path(self.mastering_reference_path).is_file():
                messagebox.showwarning(
                    "Referenz fehlt",
                    "Das Profil „Referenz-Klang angleichen“ benötigt eine vorhandene Referenzdatei.\n"
                    "Bitte im Mastering-Dialog eine Referenz wählen.")
                self._open_mastering_settings()
                return
            self.mastering_engine = "dsp"      # der Referenzabgleich läuft im DSP-Mastering
        try:
            selected_stem_outputs = self._current_stem_outputs() if manual_stem_task else ()
        except ValueError as exc:
            messagebox.showwarning("Stem-Auswahl prüfen", str(exc))
            return
        keep_vocals_internal = bool(
            auto_vocal_stage or (
                manual_stem_task and "transcription" in tasks and self.transcription_use_vocals
                and "vocals" not in selected_stem_outputs
            )
        )
        full_6s_for_midi = bool(
            manual_stem_task and "midi" in tasks and self.stem_model_name == "htdemucs_6s"
            and {"vocals", "drums", "bass", "other", "guitar", "piano"}.issubset(set(selected_stem_outputs))
        )
        if "score" in tasks and self.score_model.startswith("muscriptor"):
            from core.model_manager import find_partitur_weights
            model_size = "small" if self.score_model.endswith("small") else "medium"
            if (importlib.util.find_spec("muscriptor") is None
                    or find_partitur_weights(model_size) is None):
                self._prompt_partitur_setup(model_size, resume_pipeline=True)
                return

        if "mastering" in tasks and self.mastering_engine == "sonicmaster":
            from core.sonicmaster_manager import sonicmaster_install_status
            if not sonicmaster_install_status()["installed"]:
                self._prompt_sonicmaster_setup(resume_pipeline=True)
                return
        if "mastering" in tasks and self.mastering_engine == "damp_ml":
            from core.damp_manager import damp_install_status
            if not damp_install_status()["installed"]:
                self._prompt_damp_setup(resume_pipeline=True)
                return

        # If Qwen was selected but its optional runtime is missing, offer to
        # install it before processing; after success resume the pipeline and
        # let the existing model-download consent dialog handle the weights.
        if "transcription" in tasks and self.transcription_engine in {"qwen3-asr", "qwen", "qwen3"}:
            if importlib.util.find_spec("qwen_asr") is None:
                self._prompt_qwen_setup(resume_pipeline=True)
                return

        required = required_model_ids(
            tasks, stem_model=self.stem_model_name, whisper_model=self.whisper_model_name,
            score_model=self.score_model, transcription_engine=self.transcription_engine,
            mastering_engine=self.mastering_engine, stem_engine=self.stem_engine,
        )
        missing = missing_models(required)
        allow_downloads = False
        if missing and self.model_download_policy == "ask":
            missing_lines = "\n".join(
                f"• {item.name} ({item.status})\n  Lizenzhinweis: {item.license_note}"
                for item in missing
            )
            answer = messagebox.askyesno(
                "Lokale KI-Modelle fehlen",
                "Für die ausgewählten Funktionen fehlen lokale Modellgewichte:\n\n"
                f"{missing_lines}\n\n"
                "Sollen diese Modelle jetzt heruntergeladen und anschließend lokal gespeichert werden?\n"
                "Ohne Zustimmung startet kein Modell-Download.",
            )
            if not answer:
                self._set_status("Abgebrochen – fehlende KI-Modelle wurden nicht heruntergeladen.")
                return
            allow_downloads = True

        self.allow_model_download_for_run = allow_downloads
        self.low_memory_override_for_run = False
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.cancel_event.clear()
        self.skip_event.clear()
        self.pause_event.set()
        self.paused = False
        self.busy = True
        self.total_songs = len(self.queue_files)
        self.finished_songs = 0
        self.start_button.configure(state="disabled")
        self.pause_button.configure(state="normal", text="Ⅱ  Pause")
        self.skip_button.configure(state="normal")
        self.cancel_button.configure(state="normal")
        self._set_status("Pipeline wird gestartet ...")
        files = list(self.queue_files)
        task_names = {
            "stems": "Stem-Trennung", "midi": "MIDI-Erkennung", "analysis": "Musikanalyse",
            "score": "KI-Partitur", "mastering": "Mastering", "transcription": "Transkription",
        }
        self._open_pipeline_progress_window(
            total_songs=len(files), task_labels=[task_names.get(task, task) for task in tasks]
        )
        self._append_pipeline_progress_log("Auftrag angenommen. Musikdateien werden zuerst vorbereitet und danach Schritt für Schritt verarbeitet.")
        if auto_vocal_stage:
            self._append_pipeline_progress_log("Transkription: automatische Gesangstrennung aktiviert; Stem-Trennung läuft als zusätzliche Phase vor Qwen/Whisper.")
        if "stems" in tasks:
            if auto_vocal_stage:
                self._append_pipeline_progress_log("Automatische Vocal-Vorbereitung: Es wird nur eine interne Gesangsspur für die Transkription erstellt; keine zusätzlichen Stem-Dateien werden exportiert.")
            else:
                self._append_pipeline_progress_log("Stem-Auswahl: " + ", ".join(selected_stem_outputs))
            if keep_vocals_internal and not auto_vocal_stage:
                self._append_pipeline_progress_log("Die Gesangsspur wird intern für die Transkription behalten, aber nicht zusätzlich als öffentliche Stem-Datei gespeichert.")
            if "midi" in tasks and self.stem_model_name == "htdemucs_6s" and not full_6s_for_midi:
                self._append_pipeline_progress_log("MIDI benötigt vollständige 6-Stem-Quellen; dafür wird ein separater interner Demucs-6s-Durchlauf ausgeführt.")
        selected_stem_model = self.stem_model_name
        selected_provider_mode = self.demucs_provider_mode
        selected_whisper = self.whisper_model_name
        selected_transcription_engine = self.transcription_engine
        self._save_mastering_settings()
        selected_mastering_mode = self.mastering_mode
        selected_mastering_intensity = self.mastering_intensity
        selected_mastering_lufs = self.mastering_target_lufs
        selected_mastering_options = {
            "mastering_true_peak_db": self.mastering_true_peak_db,
            "mastering_dynamics_mode": self.mastering_dynamics_mode,
            "mastering_bass_db": self.mastering_bass_db,
            "mastering_low_mid_db": self.mastering_low_mid_db,
            "mastering_presence_db": self.mastering_presence_db,
            "mastering_air_db": self.mastering_air_db,
            "mastering_stereo_width": self.mastering_stereo_width,
            "mastering_auto_eq": self.mastering_auto_eq,
            "mastering_low_cut": self.mastering_low_cut,
            "mastering_mp3_bitrate": self.mastering_mp3_bitrate,
            "mastering_engine": self.mastering_engine,
            "mastering_ai_steps": self.mastering_ai_steps,
            "mastering_ai_custom_prompt": self.mastering_ai_custom_prompt,
            "mastering_quality_guard": self.mastering_quality_guard,
            "mastering_keep_ai_candidate": self.mastering_keep_ai_candidate,
            "mastering_reference_path": self.mastering_reference_path,
            "mastering_reference_match_loudness": self.mastering_ref_match_loudness,
            "mastering_reference_match_width": self.mastering_ref_match_width,
        }
        selected_score_model = self.score_model
        self.last_song_dirs.clear()
        if "score" in tasks and not self.task_vars["analysis"].get():
            self._set_status("Partitur benötigt Tonart-/Tempoanalyse – diese wurde automatisch ergänzt.")
        self.worker_thread = threading.Thread(
            target=self._pipeline_worker,
            args=(files, tasks, selected_stem_model, selected_whisper,
                  selected_mastering_mode, selected_mastering_intensity, selected_mastering_lufs,
                  selected_mastering_options, selected_score_model, selected_provider_mode, allow_downloads,
                  selected_transcription_engine, selected_stem_outputs, keep_vocals_internal, full_6s_for_midi),
            daemon=True,
        )
        self.worker_thread.start()

    def _wait_for_memory_approval(self, stage_label: str, available_gb: float) -> bool:
        """Ask on the Tk thread before loading a large model under low RAM."""
        decision_event = threading.Event()
        decision: dict[str, bool] = {}
        self.events.put(("resource_prompt", stage_label, available_gb, decision_event, decision))
        while not decision_event.wait(0.2):
            if self.cancel_event.is_set():
                return False
        return bool(decision.get("approved", False))

    def _pipeline_worker(self, files, tasks, stem_model, whisper_model,
                         mastering_mode="auto", mastering_intensity=0.5,
                         mastering_target_lufs=-14.0, mastering_options=None,
                         score_model="muscriptor_medium", provider_mode="recommended",
                         allow_model_download=False, transcription_engine="whisper",
                         stem_outputs=(), stem_keep_vocals_internal=False,
                         reuse_stems_for_midi=True):
        errors: list[str] = []
        skipped_sources: set[str] = set()
        failed_stages: dict[str, set[str]] = {}
        job_store = None
        song_jobs: dict[str, dict] = {}
        analysis_data: dict[str, dict] = {}
        try:
            from core.audio_io import extract_audio_to_mp3, is_video_file, prepare_audio
            input_loudness = -16.0 if self.normalize_input else None
            job_store = JobStore()
            self.current_job_store = job_store
            job_store.create([str(p) for p in files], tasks, str(self.output_root))
            # Prepare all files first. Temporary WAVs live on disk, not in RAM,
            # so later model phases can reuse them without keeping source audio arrays.
            for index, source in enumerate(files, start=1):
                if self.cancel_event.is_set():
                    break
                self.skip_event.clear()
                self.events.put(("pipeline_prepare_song", index, len(files), Path(source).name))
                self.events.put(("song_status", str(source), "Vorbereitung", ORANGE))
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                song_dir = self.output_root / f"{source.stem}_{stamp}"
                suffix = 1
                while song_dir.exists():
                    song_dir = self.output_root / f"{source.stem}_{stamp}_{suffix}"
                    suffix += 1
                song_dir.mkdir(parents=True, exist_ok=True)
                work_dir = song_dir / "_working"
                work_dir.mkdir(parents=True, exist_ok=True)
                wav = work_dir / "source_44100_stereo.wav"
                master_wav = work_dir / "source_mastering_44100_stereo.wav"
                try:
                    # Video inputs are converted locally once to a reusable 320-kbit/s
                    # MP3 audio source. Every later MusicRipper function receives this
                    # audio file (never the video container). The original MP4 stays untouched.
                    audio_source = source
                    if is_video_file(source):
                        extracted_mp3 = song_dir / "Audioquelle" / f"{source.stem}_Audio.mp3"
                        audio_source = extract_audio_to_mp3(
                            source, extracted_mp3, mp3_bitrate="320k",
                            status_callback=lambda message: self.events.put(("status", message)),
                        )
                    needs_wav = any(task in tasks for task in ("stems", "midi", "analysis", "score", "mastering"))
                    if needs_wav:
                        self.events.put(("status", f"[{index}/{len(files)}] Konvertiere {audio_source.name} nach WAV ..."))
                        prepare_audio(audio_source, wav, loudness_target=input_loudness)
                    if "mastering" in tasks:
                        prepare_audio(audio_source, master_wav, loudness_target=None)
                    song_jobs[str(source)] = {
                        "source_path": str(source),
                        "audio_source_path": str(audio_source),
                        "wav_path": str(wav if wav.exists() else audio_source),
                        "master_wav_path": str(master_wav if master_wav.exists() else wav),
                        "song_dir": str(song_dir), "output_root": str(self.output_root),
                    }
                    job_store.set_output(str(source), str(song_dir))
                    self.last_song_dirs[str(source)] = str(song_dir)
                    self.events.put(("song_dir", str(source), str(song_dir)))
                except Exception as exc:
                    error = f"{source.name}: Vorbereitung fehlgeschlagen: {exc}"
                    errors.append(error)
                    failed_stages.setdefault(str(source), set()).add("prepare")
                    job_store.set_song_status(str(source), "error", error=error)
                    self.events.put(("song_status", str(source), "Vorbereitungsfehler", "#FF6B6B"))
                    self.events.put(("status", error))

            plan = build_pipeline_plan(
                tasks, stem_model=stem_model, score_model=score_model,
                whisper_model=whisper_model,
                transcription_engine=transcription_engine,
                mastering_engine=(mastering_options or {}).get("mastering_engine", "dsp"),
                reuse_stems_for_midi=bool(reuse_stems_for_midi),
            )
            planned_stage_ids = {stage.stage_id for stage in plan}
            total_units = max(1, len(plan) * len(song_jobs))
            completed_units = 0
            self.events.put(("pipeline_plan_ready", len(plan), len(song_jobs), total_units))

            def read_analysis(source_key: str) -> dict:
                if source_key in analysis_data:
                    return analysis_data[source_key]
                info = song_jobs[source_key]
                path = Path(info["song_dir"]) / "Analyse" / "analyse.json"
                if path.is_file():
                    try:
                        analysis_data[source_key] = json.loads(path.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        analysis_data[source_key] = {}
                return analysis_data.get(source_key, {})

            for stage_index, stage in enumerate(plan, start=1):
                if self.cancel_event.is_set():
                    break
                # Unload the previous phase before checking free RAM. Otherwise
                # the previous model would still occupy RAM during the check.
                previous_model = self.worker_manager.model_key
                model_already_loaded = self.worker_manager.has_model(stage.model_id)
                if previous_model and previous_model != stage.model_id:
                    self.events.put(("model_unloading", previous_model))
                self.worker_manager.prepare_for_model(stage.model_id)
                if not stage.model_id.startswith("light:") and not model_already_loaded:
                    memory = resource_snapshot()
                    # 6 GB is a conservative system headroom target, not the
                    # model's claimed exact RAM requirement. The UI asks before
                    # proceeding; selected model quality is never downgraded.
                    memory_threshold = self.ram_reserve_gb
                    if stage.model_id == "sonicmaster":
                        memory_threshold = max(memory_threshold, 18.0)
                    if memory.total_ram_gb > 0 and memory.available_ram_gb < memory_threshold:
                        if not getattr(self, "low_memory_override_for_run", False):
                            approved = self._wait_for_memory_approval(
                                stage.label, memory.available_ram_gb
                            )
                            if not approved:
                                self.cancel_event.set()
                                break
                            self.low_memory_override_for_run = True
                        elif memory.available_ram_gb < 3.0:
                            approved = self._wait_for_memory_approval(
                                stage.label, memory.available_ram_gb
                            )
                            if not approved:
                                self.cancel_event.set()
                                break
                job_store.set_stage(stage.stage_id)
                self.events.put(("status", f"Modellphase: {stage.label} · {stage.model_id}"))
                self.events.put(("pipeline_stage_started", stage_index, len(plan), stage.label, stage.description,
                                 stage.model_id, len(song_jobs), completed_units, total_units))
                if stage.task in {"stems", "midi_stems"}:
                    selected_path = (
                        "CPU ausdrücklich ausgewählt" if provider_mode == "cpu"
                        else "DirectML wird nach RAM-Vorprüfung getestet"
                    )
                    self.events.put(("compute_device_testing", stage.label, selected_path))
                elif stage.task == "mastering_ai":
                    self.events.put(("compute_device_testing", stage.label, "SonicMaster bestimmt Gerät beim Modellstart (CUDA oder CPU)"))
                elif stage.task == "mastering_damp":
                    self.events.put(("compute_device_testing", stage.label, "CPU · DAMP ML-Soundqualitätsoptimierung wird vorbereitet"))
                elif stage.task in {"midi", "score_ai", "transcription"}:
                    self.events.put(("compute_device_testing", stage.label, "CPU ausgewählt / Modellstart läuft"))
                elif stage.task in {"mastering", "analysis", "score_export"}:
                    self.events.put(("compute_device_testing", stage.label, "CPU · lokale DSP-/Analyseverarbeitung"))
                stage_jobs: list[dict] = []

                for source in files:
                    source_key = str(source)
                    if source_key not in song_jobs or source_key in skipped_sources:
                        continue
                    info = song_jobs[source_key]
                    song_dir = Path(info["song_dir"])
                    base = dict(info)
                    if stage.task == "stems":
                        base["output_dir"] = str(song_dir / "Stemtrennung")
                    elif stage.task == "midi_stems":
                        base["output_dir"] = str(song_dir / "MIDI" / "_source_stems")
                    elif stage.task == "midi":
                        midi_dir = song_dir / "MIDI"
                        base["output_dir"] = str(midi_dir)
                        if "stems" in tasks and stem_model == "htdemucs_6s" and "midi_stems" not in planned_stage_ids:
                            base["precomputed_stem_dir"] = str(song_dir / "Stemtrennung")
                        else:
                            base["precomputed_stem_dir"] = str(midi_dir / "_source_stems")
                        if not Path(base["precomputed_stem_dir"]).is_dir():
                            failed_stages.setdefault(source_key, set()).add("midi_stems")
                            error = f"{source.name}: MIDI übersprungen – vorbereitete 6-Stem-Dateien fehlen."
                            errors.append(error)
                            self.events.put(("status", error))
                            continue
                    elif stage.task == "analysis":
                        base["output_dir"] = str(song_dir / "Analyse")
                    elif stage.task == "score_ai":
                        base["output_dir"] = str(song_dir / "Partitur")
                        base["analysis_data"] = read_analysis(source_key)
                    elif stage.task == "score_export":
                        midi_path = song_dir / "MIDI" / "melody_chords.mid"
                        if not midi_path.is_file():
                            error = f"{source.name}: Partitur-Export übersprungen – MIDI-Datei fehlt."
                            errors.append(error)
                            failed_stages.setdefault(source_key, set()).add(stage.stage_id)
                            self.events.put(("status", error))
                            continue
                        base["output_dir"] = str(song_dir / "Partitur")
                        base["midi_path"] = str(midi_path)
                        base["analysis_data"] = read_analysis(source_key)
                    elif stage.task in {"mastering", "mastering_ai"}:
                        base["output_dir"] = str(song_dir / "Mastering")
                    elif stage.task == "mastering_damp":
                        base["output_dir"] = str(song_dir / "Mastering")
                    elif stage.task == "transcription":
                        base["output_dir"] = str(song_dir / "Transkription")
                    stage_jobs.append(base)

                # Jobs omitted from a phase because an earlier prerequisite was
                # unavailable are accounted as skipped, so the overall percentage
                # still reflects all planned song/step units.
                stage_omitted = max(0, len(song_jobs) - len(stage_jobs))
                if stage_omitted:
                    completed_units += stage_omitted
                    self.events.put(("progress", min(completed_units, total_units), total_units))
                    self.events.put(("pipeline_log", f"{stage_omitted} Song-Schritt(e) in '{stage.label}' übersprungen, weil eine Voraussetzung fehlte oder ein Song bereits übersprungen war."))

                if not stage_jobs:
                    continue

                options = {
                    "stem_model": stem_model, "stem_engine": self.stem_engine,
                    "stem_outputs": list(stem_outputs),
                    "stem_keep_vocals_internal": bool(stem_keep_vocals_internal),
                    "whisper_model": whisper_model,
                    "transcription_engine": transcription_engine,
                    "transcription_language": self.transcription_language,
                    "transcription_use_vocals": self.transcription_use_vocals,
            "transcription_auto_vocals": self.transcription_auto_vocals,
                    "score_model": score_model, "provider_mode": provider_mode,
                    "mastering_mode": mastering_mode,
                    "mastering_intensity": mastering_intensity,
                    "mastering_target_lufs": mastering_target_lufs,
                    "mastering_mp3_bitrate": (mastering_options or {}).get("mastering_mp3_bitrate", "320k"),
                    "mastering_engine": (mastering_options or {}).get("mastering_engine", "dsp"),
                    "mastering_ai_steps": (mastering_options or {}).get("mastering_ai_steps", 20),
                    "mastering_ai_custom_prompt": (mastering_options or {}).get("mastering_ai_custom_prompt", ""),
                    "mastering_quality_guard": (mastering_options or {}).get("mastering_quality_guard", True),
                    "mastering_keep_ai_candidate": (mastering_options or {}).get("mastering_keep_ai_candidate", False),
                    **(mastering_options or {}),
                    "allow_model_download": bool(allow_model_download),
                }

                model_ready_announced = False
                stage_completed = 0

                def on_worker_event(event):
                    nonlocal model_ready_announced, stage_completed, completed_units
                    kind = event[0]
                    if kind == "status":
                        self.events.put(("status", event[1]))
                    elif kind == "song_start":
                        _, source_key, stage_id, stage_index, stage_total = event
                        self.events.put(("song_status", source_key, f"{stage.label}: {stage_index}/{stage_total}", ORANGE))
                        self.events.put(("pipeline_song_started", stage.label,
                                         Path(source_key).name, stage_index, stage_total,
                                         stage_completed, completed_units, total_units))
                    elif kind == "song_done":
                        _, source_key, stage_id, result = event
                        if not model_ready_announced and not stage.model_id.startswith("light:"):
                            model_ready_announced = True
                            self.events.put(("model_ready", stage.model_id))
                        job_store.complete_stage(source_key, stage_id)
                        if isinstance(result, dict) and result.get("compute_device"):
                            self.events.put(("compute_device", stage.label, result["compute_device"]))
                        if stage_id == "analysis" and isinstance(result, dict):
                            analysis_data[source_key] = result
                        stage_completed += 1
                        completed_units += 1
                        self.events.put(("progress", min(completed_units, total_units), total_units))
                        self.events.put(("pipeline_song_finished", stage.label, Path(source_key).name, "Fertig",
                                         stage_completed, len(stage_jobs), completed_units, total_units))
                    elif kind == "song_error":
                        _, source_key, stage_id, error_text = event
                        failed_stages.setdefault(source_key, set()).add(stage_id)
                        errors.append(f"{Path(source_key).name} · {stage.label}: {error_text}")
                        job_store.set_song_status(source_key, "error", error=error_text)
                        self.events.put(("song_status", source_key, "Fehler", "#FF6B6B"))
                        self.events.put(("status", f"{Path(source_key).name}: {error_text}"))
                        stage_completed += 1
                        completed_units += 1
                        self.events.put(("progress", min(completed_units, total_units), total_units))
                        self.events.put(("pipeline_song_finished", stage.label, Path(source_key).name, "Fehler",
                                         stage_completed, len(stage_jobs), completed_units, total_units))
                    elif kind == "phase_done":
                        if not model_ready_announced and not stage.model_id.startswith("light:"):
                            self.events.put(("model_load_finished_without_success", stage.model_id))
                    elif kind == "song_skipped":
                        _, source_key, stage_id = event
                        skipped_sources.add(source_key)
                        job_store.set_song_status(source_key, "skipped")
                        self.events.put(("song_status", source_key, "Übersprungen", MUTED))
                        stage_completed += 1
                        completed_units += 1
                        self.events.put(("progress", min(completed_units, total_units), total_units))
                        self.events.put(("pipeline_song_finished", stage.label, Path(source_key).name, "Übersprungen",
                                         stage_completed, len(stage_jobs), completed_units, total_units))

                completed = self.worker_manager.run_phase(
                    stage_id=stage.stage_id, task=stage.task, model_key=stage.model_id,
                    jobs=stage_jobs, options=options, on_event=on_worker_event,
                    cancel_event=self.cancel_event, skip_event=self.skip_event,
                    pause_event=self.pause_event,
                )
                # Lightweight utility phases (analysis, score export, DSP) do
                # not own a large model; do not keep their worker in memory.
                if stage.model_id.startswith("light:"):
                    self.worker_manager.unload_now()
                    self.events.put(("model_unloaded",))
                if not completed or self.cancel_event.is_set():
                    break

            cancelled = self.cancel_event.is_set()
            for source in files:
                source_key = str(source)
                if source_key in skipped_sources:
                    continue
                if source_key not in song_jobs:
                    continue
                if source_key in failed_stages:
                    job_store.set_song_status(source_key, "error")
                    self.events.put(("song_status", source_key, "Fehler", "#FF6B6B"))
                elif cancelled:
                    job_store.set_song_status(source_key, "cancelled")
                    self.events.put(("song_status", source_key, "Abgebrochen", ORANGE))
                else:
                    job_store.set_song_status(source_key, "completed")
                    self.events.put(("song_status", source_key, "Fertig", GREEN))
                    song_dir_path = Path(song_jobs[source_key]["song_dir"])
                    self._finalize_song_outputs(source, song_dir_path, tasks, plan, read_analysis(source_key),
                                                [e for e in errors if e.startswith(source.name)])
                    # Remove only temporary normalized source files after success.
                    shutil.rmtree(song_dir_path / "_working", ignore_errors=True)

            if job_store is not None:
                job_store.finish(cancelled=cancelled, errors=errors)
        except BaseException as exc:
            errors.append(str(exc))
            try:
                if job_store is not None and job_store.path is not None:
                    job_store.finish(cancelled=self.cancel_event.is_set(), errors=errors)
            except Exception:
                pass
            self.events.put(("status", f"Pipeline-Fehler: {exc}"))
        finally:
            # Keep the last model worker cached for the configured idle period.
            self.current_job_store = None
            self.events.put(("pipeline_done", errors, self.cancel_event.is_set()))

    def _finalize_song_outputs(self, source: Path, song_dir: Path, tasks, plan, analysis: dict, song_errors):
        """Nach erfolgreicher Verarbeitung: Stem-Format umwandeln und Songblatt schreiben."""
        if "stems" in tasks and self.stem_export_format != "wav":
            try:
                from core.export_formats import convert_stem_folder
                self.events.put(("status", f"{source.name}: Stems werden nach {self.stem_export_format.upper()} umgewandelt ..."))
                convert_stem_folder(song_dir / "Stemtrennung", self.stem_export_format)
            except Exception as exc:
                log_exception("Stem-Formatumwandlung fehlgeschlagen")
                self.events.put(("status", f"{source.name}: Stem-Formatumwandlung fehlgeschlagen ({exc}); WAV bleibt erhalten."))
        if self.create_song_report:
            try:
                from core.report import build_song_report
                build_song_report(song_dir, title=source.stem, source_path=source, analysis=analysis,
                                  tasks=[stage.label for stage in plan], errors=song_errors)
            except Exception:
                log_exception("Songblatt konnte nicht erstellt werden")

    def toggle_pause(self):
        if not self.busy:
            return
        if self.paused:
            self.paused = False
            self.pause_event.set()
            self.pause_button.configure(text="Ⅱ  Pause")
            self._set_status("Verarbeitung fortgesetzt.")
        else:
            self.paused = True
            self.pause_event.clear()
            self.pause_button.configure(text="▶  Fortsetzen")
            self._set_status("Pause – wird nach dem aktuellen Verarbeitungsschritt angehalten.")

    def skip_current(self):
        if self.busy:
            self.skip_event.set()
            self.pause_event.set()
            self.paused = False
            self._set_status("Aktueller Song wird übersprungen – die laufende Berechnung wird sofort abgebrochen.")

    def cancel_pipeline(self):
        if self.busy:
            self.cancel_event.set()
            self.pause_event.set()
            self.paused = False
            self.cancel_button.configure(text="Abbruch läuft …", state="disabled")
            self._set_status("Abbruch angefordert – der laufende KI-Unterprozess wird beendet und die Warteschlange gestoppt.")

    def _drain_events(self):
        """Verarbeite UI-Ereignisse; ein Fehler in einem Handler darf die Schleife nie beenden."""
        try:
            self._drain_events_inner()
        except Exception:
            kind = self._current_event_kind
            log_exception(f"Fehler bei der Verarbeitung des UI-Ereignisses '{kind}'")
            try:
                self._set_status(f"Interner Fehler bei '{kind}' – Details im Protokoll (Einstellungen → Diagnose).")
            except Exception:
                pass
            if kind == "pipeline_done":
                self._force_idle_state()
        finally:
            try:
                if self.winfo_exists():
                    self.after(120, self._drain_events)
            except Exception:
                pass

    def _force_idle_state(self):
        """Notfall-Rücksetzung, falls die Abschluss-Behandlung scheiterte (Buttons bleiben sonst gesperrt)."""
        self.busy = False
        self.paused = False
        self.pause_event.set()
        for name, kwargs in (("start_button", {"state": "normal"}),
                             ("pause_button", {"state": "disabled", "text": "Ⅱ  Pause"}),
                             ("skip_button", {"state": "disabled"}),
                             ("cancel_button", {"state": "disabled", "text": "Abbrechen"})):
            widget = getattr(self, name, None)
            try:
                if widget is not None and widget.winfo_exists():
                    widget.configure(**kwargs)
            except Exception:
                pass
        try:
            self.global_status.configure(text="BEREIT", text_color=GREEN)
        except Exception:
            pass

    def report_callback_exception(self, exc_type, exc_value, exc_tb):
        """Tk ruft das für Fehler in Button-/Menü-Callbacks auf: protokollieren statt stumm verlieren."""
        message = log_exception("Unbehandelter Fehler in der Oberfläche", exc_type, exc_value, exc_tb)
        try:
            self._set_status(f"Fehler: {message} (Details im Protokoll)")
        except Exception:
            pass

    def _drain_events_inner(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                self._current_event_kind = kind
                if kind == "queue_meta":
                    _, source_key, info = event
                    self.queue_meta[source_key] = info
                    label = self.queue_meta_labels.get(source_key)
                    if label is not None and label.winfo_exists():
                        label.configure(text=self._queue_meta_text(Path(source_key)))
                    continue
                if kind == "song_dir":
                    _, source_key, folder = event
                    self.last_song_dirs[source_key] = folder
                    opener = self.queue_open_buttons.get(source_key)
                    if opener is not None and opener.winfo_exists():
                        opener.configure(state="normal")
                    continue
                if kind == "qwen_setup_done":
                    _, success, detail = event
                    window = getattr(self, "_qwen_setup_window", None)
                    bar = getattr(self, "_qwen_setup_bar", None)
                    label = getattr(self, "_qwen_setup_label", None)
                    try:
                        if bar is not None:
                            bar.stop()
                        if label is not None and label.winfo_exists():
                            label.configure(text="Installation erfolgreich abgeschlossen." if success else "Installation fehlgeschlagen.")
                        if window is not None and window.winfo_exists():
                            window.protocol("WM_DELETE_WINDOW", window.destroy)
                            window.after(900, window.destroy)
                    except Exception:
                        pass
                    if success:
                        importlib.invalidate_caches()   # frisch installierte Pakete sofort auffindbar machen
                        messagebox.showinfo("Qwen3-ASR eingerichtet", "Die Qwen-Engine ist installiert. Jetzt wird das gewählte Modell separat geladen.")
                        self._refresh_transcription_model_status()
                        download_model = getattr(self, "_qwen_resume_download_model", None)
                        self._qwen_resume_download_model = None
                        if download_model:
                            self.after(250, lambda model_id=download_model: self._install_catalog_model(model_id))
                        if getattr(self, "_qwen_resume_pipeline", False):
                            self._qwen_resume_pipeline = False
                            self.after(500, self.start_pipeline)
                    else:
                        self._qwen_resume_pipeline = False
                        messagebox.showerror("Qwen3-ASR Installation fehlgeschlagen", detail[-2800:])
                elif kind == "status":
                    self._set_status(event[1])
                    current_label = getattr(self, "pipeline_detail_current", None)
                    if current_label is not None:
                        try:
                            if current_label.winfo_exists():
                                current_label.configure(text=str(event[1])[:260])
                        except Exception:
                            pass
                    self._append_pipeline_progress_log(str(event[1]))
                elif kind == "pipeline_plan_ready":
                    _, stage_count, song_count, total_units = event
                    self.pipeline_detail_phase_text = f"Verarbeitungsplan: {stage_count} Phasen für {song_count} Songs"
                    self._update_pipeline_phase_progress(0, 1)
                    self._append_pipeline_progress_log(
                        f"Verarbeitungsplan erstellt: {stage_count} Phasen · {song_count} Songs · {total_units} Song-Schritte."
                    )
                elif kind == "pipeline_prepare_song":
                    _, index, total, song_name = event
                    self.pipeline_detail_phase_text = f"Vorbereitung · Song {index}/{total}: {song_name}"
                    self._update_pipeline_phase_progress(index - 1, total)
                    current_label = getattr(self, "pipeline_detail_current", None)
                    if current_label is not None:
                        try:
                            if current_label.winfo_exists():
                                current_label.configure(text=f"Bereite Song {index}/{total} vor: {song_name}")
                        except Exception:
                            pass
                    self._append_pipeline_progress_log(f"VORBEREITUNG {index}/{total}: {song_name} · Audioquelle prüfen und WAV vorbereiten")
                elif kind == "pipeline_stage_started":
                    _, stage_index, stage_count, stage_label, description, model_id, stage_total, done, total = event
                    self.pipeline_detail_phase_text = (
                        f"Phase {stage_index}/{stage_count}: {stage_label} · Songs 0/{stage_total}"
                    )
                    self._update_pipeline_phase_progress(0, stage_total)
                    current_label = getattr(self, "pipeline_detail_current", None)
                    if current_label is not None:
                        try:
                            if current_label.winfo_exists():
                                current_label.configure(text=f"{stage_label} · Modell/Engine: {model_id}")
                        except Exception:
                            pass
                    self._update_pipeline_progress(done, total)
                    self._append_pipeline_progress_log(
                        f"PHASE {stage_index}/{stage_count} START: {stage_label} · {model_id} · {description}"
                    )
                elif kind == "pipeline_song_started":
                    _, stage_label, song_name, index, stage_total, stage_done, done, overall = event
                    self.pipeline_detail_phase_text = (
                        f"{stage_label} · Phase-Songs {stage_done}/{stage_total} · Aktuell {index}/{stage_total}"
                    )
                    self._update_pipeline_phase_progress(stage_done, stage_total)
                    current_label = getattr(self, "pipeline_detail_current", None)
                    if current_label is not None:
                        try:
                            if current_label.winfo_exists():
                                current_label.configure(text=f"{stage_label} · Song {index}/{stage_total}: {song_name}")
                        except Exception:
                            pass
                    self._update_pipeline_progress(done, overall)
                    self._append_pipeline_progress_log(f"STARTE: {stage_label} · Song {index}/{stage_total}: {song_name}")
                elif kind == "pipeline_song_finished":
                    _, stage_label, song_name, outcome, stage_done, stage_total, done, overall = event
                    self.pipeline_detail_phase_text = (
                        f"{stage_label} · {outcome}: {stage_done}/{stage_total} Songs in dieser Phase erledigt"
                    )
                    self._update_pipeline_phase_progress(stage_done, stage_total)
                    self._update_pipeline_progress(done, overall)
                    self._append_pipeline_progress_log(
                        f"{outcome.upper()}: {stage_label} · {song_name} · Phase {stage_done}/{stage_total} · Gesamt {done}/{overall}"
                    )
                elif kind == "pipeline_log":
                    self._append_pipeline_progress_log(str(event[1]))
                elif kind == "song_status":
                    _, source, text, color = event
                    if source in self.queue_rows:
                        try:
                            self.queue_rows[source][0].configure(text=text, text_color=color)
                        except Exception:
                            pass
                elif kind == "progress":
                    _, done, total = event
                    self.global_progress.set(done / max(1, total))
                    self._update_pipeline_progress(done, total)
                elif kind == "hardware":
                    self.hardware_profile = event[1]
                    self._render_hardware_summary()
                elif kind == "model_inventory":
                    _, models, state, error = event
                    self._render_model_inventory(models, state, error)
                elif kind == "local_models_scan_done":
                    _, found, error = event
                    for button in list(getattr(self, "_model_scan_buttons", [])):
                        try:
                            if button.winfo_exists():
                                button.configure(state="normal", text="Modelle einlesen")
                        except Exception:
                            pass
                    if error:
                        messagebox.showerror("Modelle einlesen", f"Die Modellsuche ist fehlgeschlagen: {error}")
                    else:
                        if found:
                            details = "\n".join(f"{key}: {path}" for key, path in found.items())
                            messagebox.showinfo("Modelle eingelesen", f"{len(found)} Modellpfad(e) gefunden und registriert:\n\n{details}")
                        else:
                            messagebox.showinfo("Modelle einlesen", "Im gewählten Ordner wurden keine vollständigen unterstützten Modelle gefunden. Die Suche hat alle Unterordner geprüft.")
                    self._refresh_model_inventory()
                elif kind == "catalog_model_download_status":
                    _, detail = event
                    detail_text = str(detail)
                    percent = None
                    if detail_text.startswith("DOWNLOAD_PROGRESS|"):
                        parts = detail_text.split("|", 2)
                        try:
                            percent = max(0, min(100, int(parts[1])))
                        except (IndexError, ValueError):
                            percent = None
                        detail_text = parts[2] if len(parts) > 2 else "Modell-Dateien werden geladen ..."
                    self._set_status(detail_text)
                    self._append_pipeline_progress_log(f"MODELLDOWNLOAD: {detail_text}")
                    label = getattr(self, "catalog_model_download_label", None)
                    if label is not None and label.winfo_exists():
                        label.configure(text=detail_text)
                    percent_label = getattr(self, "catalog_model_download_percent", None)
                    if percent_label is not None and percent_label.winfo_exists():
                        if percent is not None:
                            percent_label.configure(text=f"Downloadfortschritt: {percent} %")
                        else:
                            percent_label.configure(text="Der aktuelle Installationsschritt läuft ...")
                    progress = getattr(self, "catalog_model_download_progress", None)
                    if progress is not None and progress.winfo_exists() and percent is not None:
                        progress.stop()
                        progress.configure(mode="determinate")
                        progress.set(percent / 100.0)
                    try:
                        self.resource_text.configure(text=f"Modell-Download: {detail_text}")
                    except Exception:
                        pass
                elif kind == "catalog_model_download_done":
                    _, model_id, success, detail = event
                    self.catalog_model_download_busy = False
                    self._close_catalog_model_download_window()
                    if success:
                        self._set_status(f"Modell erfolgreich installiert: {model_id}")
                        messagebox.showinfo("Modell bereit", f"Das Modell wurde lokal gespeichert und geprüft.\n\n{detail}")
                    elif "abgebrochen" in str(detail).casefold():
                        self._set_status(f"Modelldownload abgebrochen: {model_id}")
                        messagebox.showinfo("Modelldownload abgebrochen", str(detail))
                    else:
                        self._set_status(f"Modellinstallation fehlgeschlagen: {model_id}")
                        messagebox.showerror("Modellinstallation fehlgeschlagen", str(detail))
                    self._refresh_model_inventory()
                    self._refresh_transcription_model_status()
                elif kind == "compute_device_testing":
                    _, stage_label, device_label = event
                    if hasattr(self, "compute_device_label") and self.compute_device_label.winfo_exists():
                        self.compute_device_label.configure(
                            text=f"Recheneinheit · {stage_label}: {device_label}",
                            text_color=ORANGE,
                        )
                elif kind == "compute_device":
                    _, stage_label, device_label = event
                    if hasattr(self, "compute_device_label") and self.compute_device_label.winfo_exists():
                        self.compute_device_label.configure(
                            text=f"Tatsächliche Recheneinheit · {stage_label}: {device_label}",
                            text_color=GREEN if "GPU" in device_label or "DirectML" in device_label or "CUDA" in device_label else MUTED,
                        )
                elif kind == "model_loading":
                    _, model_key = event
                    self.model_status_label.configure(text=f"KI-Modell wird geladen: {model_key}", text_color=ORANGE)
                    self.model_loading_progress.start()
                    self._append_pipeline_progress_log(f"MODELL LADEN: {model_key} · Worker wird vorbereitet und Gewichte werden geöffnet")
                elif kind == "model_reusing":
                    _, model_key = event
                    self.model_loading_progress.stop()
                    self.model_loading_progress.set(1)
                    self.model_status_label.configure(text=f"Lokales Modell bereits geladen – wird wiederverwendet: {model_key}", text_color=GREEN)
                    self._append_pipeline_progress_log(f"MODELL WIEDERVERWENDEN: {model_key} · kein erneutes Laden nötig")
                elif kind == "model_ready":
                    _, model_key = event
                    self.model_loading_progress.stop()
                    self.model_loading_progress.set(1)
                    self.model_status_label.configure(text=f"KI-Modell bereit und wird wiederverwendet: {model_key}", text_color=GREEN)
                    self._append_pipeline_progress_log(f"MODELL BEREIT: {model_key}")
                elif kind == "model_unloading":
                    _, model_key = event
                    self.model_loading_progress.stop()
                    self.model_loading_progress.set(0)
                    self.model_status_label.configure(text=f"Gebe Speicher frei: {model_key}", text_color=ORANGE)
                    self._append_pipeline_progress_log(f"MODELL ENTLADEN: {model_key} · Arbeitsspeicher wird freigegeben")
                elif kind == "model_load_finished_without_success":
                    _, model_key = event
                    self.model_loading_progress.stop()
                    self.model_loading_progress.set(0)
                    self.model_status_label.configure(text=f"Modellphase ohne erfolgreiches Ergebnis beendet: {model_key}", text_color=ORANGE)
                elif kind == "model_unloaded":
                    self.model_loading_progress.stop()
                    self.model_loading_progress.set(0)
                    self.model_status_label.configure(text="KI-Modell entladen – Arbeitsspeicher freigegeben", text_color=MUTED)
                    self._append_pipeline_progress_log("MODELL ENTLADEN · Worker beendet, Arbeitsspeicher freigegeben")
                elif kind == "resource_prompt":
                    _, stage_label, available_gb, decision_event, decision = event
                    approved = messagebox.askyesno(
                        "Wenig Arbeitsspeicher vor KI-Modellstart",
                        f"Vor '{stage_label}' sind nur {available_gb:.1f} GB RAM verfügbar.\n\n"
                        "Die Qualitätsstufe bleibt unverändert. Möchtest du trotzdem fortfahren?\n\n"
                        "Empfohlen: Andere Programme schließen, um Windows genügend Speicher zu lassen.",
                    )
                    decision["approved"] = approved
                    decision_event.set()
                elif kind == "sonicmaster_setup_status":
                    _, text_value = event
                    label = getattr(self, "sonicmaster_setup_label", None)
                    if label is not None and label.winfo_exists():
                        label.configure(text=text_value)
                elif kind == "sonicmaster_setup_progress":
                    _, percent, detail = event
                    label = getattr(self, "sonicmaster_setup_label", None)
                    bar = getattr(self, "sonicmaster_setup_progress", None)
                    if bar is not None and bar.winfo_exists():
                        try:
                            bar.stop()
                            bar.configure(mode="determinate")
                            bar.set(percent / 100.0)
                        except Exception:
                            pass
                    if label is not None and label.winfo_exists():
                        label.configure(text=f"Lade Modellgewichte: {percent}%\n{detail}")
                elif kind == "sonicmaster_setup_done":
                    _, success, details = event
                    self.sonicmaster_setup_busy = False
                    window = self.sonicmaster_setup_window
                    if window is not None:
                        try:
                            if window.winfo_exists():
                                window.grab_release()
                                window.destroy()
                        except Exception:
                            pass
                    self.sonicmaster_setup_window = None
                    self.sonicmaster_setup_label = None
                    self.sonicmaster_setup_progress = None
                    if success:
                        self._set_status("SonicMaster ist lokal installiert und kann offline verwendet werden.")
                        self._refresh_model_inventory()
                        messagebox.showinfo("KI-Mastering bereit", details + "\n\nDie Mastering-Pipeline wird jetzt fortgesetzt.")
                        if self.sonicmaster_setup_resume_pipeline:
                            self.sonicmaster_setup_resume_pipeline = False
                            self.after(250, self.start_pipeline)
                    else:
                        self.sonicmaster_setup_resume_pipeline = False
                        messagebox.showerror("SonicMaster-Einrichtung fehlgeschlagen", details + "\n\nDSP-Mastering und alle übrigen Funktionen bleiben verfügbar.")
                        self._set_status("SonicMaster ist nicht eingerichtet; DSP-Mastering bleibt verfügbar.")
                elif kind == "damp_setup_status":
                    _, text_value = event
                    label = getattr(self, "damp_setup_label", None)
                    if label is not None and label.winfo_exists():
                        label.configure(text=str(text_value))
                    self._append_pipeline_progress_log(f"DAMP-EINRICHTUNG: {text_value}")
                elif kind == "damp_setup_progress":
                    _, percent, detail = event
                    bar = getattr(self, "damp_setup_progress", None)
                    label = getattr(self, "damp_setup_label", None)
                    if bar is not None and bar.winfo_exists():
                        bar.stop()
                        bar.configure(mode="determinate")
                        bar.set(max(0, min(100, int(percent))) / 100.0)
                    if label is not None and label.winfo_exists():
                        label.configure(text=f"DAMP-Download: {percent}%\n{detail}")
                elif kind == "damp_setup_done":
                    _, success, details = event
                    self.damp_setup_busy = False
                    bar = getattr(self, "damp_setup_progress", None)
                    if bar is not None:
                        try:
                            bar.stop()
                        except Exception:
                            pass
                    window = getattr(self, "damp_setup_window", None)
                    if window is not None:
                        try:
                            if window.winfo_exists():
                                window.grab_release()
                                window.destroy()
                        except Exception:
                            pass
                    self.damp_setup_window = None
                    self.damp_setup_label = None
                    self.damp_setup_progress = None
                    self._refresh_model_inventory()
                    if success:
                        self._set_status("DAMP ML wurde lokal installiert und geprüft.")
                        self._append_pipeline_progress_log(str(details))
                        messagebox.showinfo("DAMP ML bereit", str(details) + "\n\nDie ausgewählte Mastering-Engine kann jetzt offline verwendet werden.")
                        if self.damp_setup_resume_pipeline:
                            self.damp_setup_resume_pipeline = False
                            self.after(250, self.start_pipeline)
                    else:
                        self.damp_setup_resume_pipeline = False
                        self._set_status("DAMP ML konnte nicht eingerichtet werden. SonicMaster und DSP bleiben verfügbar.")
                        messagebox.showerror("DAMP ML-Einrichtung fehlgeschlagen", str(details) + "\n\nEs wurde kein ungeprüftes Archiv installiert.")
                elif kind == "partitur_setup_status":
                    _, text_value, percent = event
                    self._append_pipeline_progress_log(f"MUSCRIPTOR-EINRICHTUNG: {text_value}")
                    label = getattr(self, "partitur_setup_label", None)
                    if label is not None and label.winfo_exists():
                        label.configure(text=text_value)
                    progress = getattr(self, "partitur_setup_progress", None)
                    if progress is not None and progress.winfo_exists():
                        progress.stop()
                        if percent is None:
                            progress.configure(mode="indeterminate")
                            progress.start()
                        else:
                            progress.configure(mode="determinate")
                            progress.set(percent / 100.0)
                elif kind == "partitur_setup_done":
                    _, success, details = event
                    self.partitur_setup_busy = False
                    window = self.partitur_setup_window
                    if window is not None:
                        try:
                            if window.winfo_exists():
                                window.grab_release()
                                window.destroy()
                        except Exception:
                            pass
                    self.partitur_setup_window = None
                    self.partitur_setup_label = None
                    self.partitur_setup_progress = None
                    if success:
                        self.partitur_access_blocked = False
                        self.partitur_access_block_reason = ""
                        self._refresh_model_inventory()
                        saved_settings = _read_settings()
                        saved_settings["partitur_access_blocked"] = False
                        saved_settings["partitur_access_block_reason"] = ""
                        _write_settings(saved_settings)
                        self._set_status("MuScriptor ist lokal eingerichtet und kann verwendet werden.")
                        messagebox.showinfo("KI-Partitur bereit", "MuScriptor wurde installiert und die Modellgewichte wurden lokal gespeichert.\n\nDie Partitur-Verarbeitung kann jetzt starten.")
                        if self.partitur_setup_resume_pipeline:
                            self.partitur_setup_resume_pipeline = False
                            self.after(250, self.start_pipeline)
                        if self.active_page == "score":
                            self.after(150, lambda: self._show_page("score"))
                    else:
                        from core.partitur_setup import is_hf_access_denied_message
                        if is_hf_access_denied_message(details):
                            self.partitur_access_blocked = True
                            self.partitur_access_block_reason = details[:1800]
                            saved_settings = _read_settings()
                            saved_settings["partitur_access_blocked"] = True
                            saved_settings["partitur_access_block_reason"] = self.partitur_access_block_reason
                            _write_settings(saved_settings)
                        fallback_offered = False
                        if is_hf_access_denied_message(details):
                            requested_size = getattr(self, "partitur_setup_model_size", "medium")
                            try:
                                from core.model_manager import find_partitur_weights
                                from core.partitur_setup import installed_fallback_after_access_denied
                                fallback_size = installed_fallback_after_access_denied(
                                    requested_size,
                                    medium_package_ready=importlib.util.find_spec("muscriptor") is not None,
                                    medium_weights_ready=find_partitur_weights("medium") is not None,
                                )
                            except Exception:
                                fallback_size = None
                            if fallback_size == "medium":
                                use_medium = messagebox.askyesno(
                                    "Small ist nicht freigegeben – Medium ist bereits bereit",
                                    "Hugging Face hat den Zugriff auf MuScriptor Small (HTTP 401/403) verweigert. "
                                    "Das ist eine Freigabe für genau dieses Modellkonto und kann nicht durch MusicRipper umgangen werden.\n\n"
                                    "Gute Nachricht: MuScriptor Medium ist bereits vollständig lokal installiert. "
                                    "Es ist die größere Qualitätsvariante und benötigt keinen neuen Download.\n\n"
                                    "Soll MusicRipper jetzt auf MuScriptor Medium umschalten und den Auftrag damit fortsetzen?",
                                )
                                if use_medium:
                                    self.score_model = "muscriptor_medium"
                                    score_label = next(
                                        (label for label, model_id in SCORE_MODEL_OPTIONS.items()
                                         if model_id == "muscriptor_medium"),
                                        "MuScriptor Medium (Qualität, CPU)",
                                    )
                                    score_var = getattr(self, "score_model_var", None)
                                    if score_var is not None:
                                        score_var.set(score_label)
                                    self._save_mastering_settings()
                                    self._set_status("MuScriptor Small ist gesperrt. Der Auftrag wird mit dem bereits installierten MuScriptor Medium fortgesetzt.")
                                    self._append_pipeline_progress_log("MuScriptor Small: HTTP 401/403. Auf das vorhandene Medium-Modell gewechselt; kein erneuter Download.")
                                    fallback_offered = True
                                    if self.partitur_setup_resume_pipeline:
                                        self.partitur_setup_resume_pipeline = False
                                        self.after(250, self.start_pipeline)
                                    else:
                                        messagebox.showinfo("MuScriptor Medium ist bereit", "Die Modellauswahl wurde auf MuScriptor Medium umgestellt. Du kannst die Partitur-Erkennung jetzt ohne zusätzlichen Modelldownload starten.")
                                    if self.active_page == "score":
                                        self.after(150, lambda: self._show_page("score"))
                                else:
                                    continue_without_score = messagebox.askyesno(
                                        "Small ist gesperrt – ohne Partitur fortfahren?",
                                        "MuScriptor Small kann mit diesem Konto derzeit nicht geladen werden. "
                                        "MuScriptor Medium ist bereits lokal vorhanden, wurde aber nicht ausgewählt.\n\n"
                                        "Möchtest du die übrigen Verarbeitungsschritte ohne KI-Partitur starten?",
                                    )
                                    if continue_without_score and self.partitur_setup_resume_pipeline:
                                        score_var = getattr(self, "task_vars", {}).get("score")
                                        if score_var is not None:
                                            score_var.set(False)
                                        self.task_selection["score"] = False
                                        self.partitur_setup_resume_pipeline = False
                                        self._append_pipeline_progress_log("MuScriptor Small gesperrt; Partitur-Schritt auf Wunsch ausgelassen. Andere Phasen werden fortgesetzt.")
                                        self.after(250, self.start_pipeline)
                                        fallback_offered = True
                                    elif continue_without_score:
                                        self._set_status("KI-Partitur ausgelassen. Andere Funktionen bleiben verfügbar.")
                                        fallback_offered = True
                        if fallback_offered:
                            self._set_status("MuScriptor Medium ist ausgewählt; die Small-Freigabe bleibt optional.")
                            continue
                        messagebox.showerror(
                            "KI-Partitur konnte nicht eingerichtet werden",
                            details + "\n\nBei HTTP 401/403 führt MusicRipper keine weiteren Downloadversuche aus, bis du die Modellfreigabe bestätigt und den erneuten Prüfversuch ausdrücklich gestartet hast.\n\nMastering, Stem-Trennung, MIDI und Analyse funktionieren weiterhin unabhängig davon.",
                        )
                        self._set_status("MuScriptor-Einrichtung fehlgeschlagen; andere Funktionen bleiben verfügbar.")
                elif kind == "pipeline_done":
                    _, errors, cancelled = event
                    self._finish_pipeline_progress_window(errors, cancelled)
                    self.model_loading_progress.stop()
                    self.model_loading_progress.set(1 if self.worker_manager.model_key else 0)
                    if self.worker_manager.model_key:
                        idle_label = (
                            "bis Programmende" if self.model_idle_unload_seconds >= 10**8 else
                            "sofort" if self.model_idle_unload_seconds == 0 else
                            f"nach {self.model_idle_unload_seconds // 60} Min."
                        )
                        self.model_status_label.configure(
                            text=f"KI-Modell im Leerlauf (Entladung {idle_label}): {self.worker_manager.model_key}",
                            text_color=GREEN,
                        )
                    else:
                        self.model_status_label.configure(text="KI-Modell: nicht geladen", text_color=MUTED)
                    self.busy = False
                    self.paused = False
                    self.pause_event.set()
                    for name, kwargs in (
                        ("start_button", {"state": "normal"}),
                        ("pause_button", {"state": "disabled", "text": "Ⅱ  Pause"}),
                        ("skip_button", {"state": "disabled"}),
                        ("cancel_button", {"state": "disabled", "text": "Abbrechen"}),
                    ):
                        widget = getattr(self, name, None)
                        try:
                            if widget is not None and widget.winfo_exists():
                                widget.configure(**kwargs)
                        except Exception:
                            pass
                    self.global_status.configure(text="BEREIT", text_color=GREEN)
                    if cancelled:
                        self._set_status("Pipeline abgebrochen.")
                    elif errors:
                        self._set_status(f"Pipeline beendet – {len(errors)} Fehler. Details im Status.")
                        messagebox.showwarning("MusicRipper", "Einige Songs konnten nicht verarbeitet werden:\n\n" + "\n".join(errors[:8]))
                    else:
                        self.global_progress.set(1)
                        self._set_status("Alle Songs erfolgreich verarbeitet.")
                        if self.open_output_when_done and self.last_song_dirs:
                            if messagebox.askyesno("MusicRipper",
                                                   "Die Verarbeitung ist abgeschlossen.\n\nAusgabeordner jetzt öffnen?"):
                                self.open_output_folder()
                        else:
                            messagebox.showinfo("MusicRipper", "Die Verarbeitung ist abgeschlossen.")
                # Ignore stale/unknown UI events safely.
        except queue.Empty:
            pass


if __name__ == "__main__":
    MusicRipperApp().mainloop()
