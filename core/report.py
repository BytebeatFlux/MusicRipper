"""Songblatt: fasst alle Ergebnisse eines Songs in einer HTML-/Markdown-Datei zusammen."""
from __future__ import annotations

import html
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from core.version import APP_NAME, APP_VERSION

_SRT_BLOCK = re.compile(
    r"(\d+)\s*\n(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)\s*\n(.*?)(?:\n\s*\n|\Z)", re.S
)


def parse_srt(text: str) -> list[tuple[float, float, str]]:
    """SRT -> [(Start s, Ende s, Text)]."""
    entries = []
    for match in _SRT_BLOCK.finditer(text.replace("\r\n", "\n") + "\n\n"):
        g = match.groups()
        start = int(g[1]) * 3600 + int(g[2]) * 60 + int(g[3]) + int(g[4]) / 1000
        end = int(g[5]) * 3600 + int(g[6]) * 60 + int(g[7]) + int(g[8]) / 1000
        body = " ".join(line.strip() for line in g[9].strip().splitlines())
        if body:
            entries.append((start, end, body))
    return entries


def chords_over_lyrics(lyrics: list[tuple[float, float, str]], chord_segments: list[dict]) -> list[tuple[str, str]]:
    """Liedzeilen mit den Akkorden, die während der Zeile erklingen (aufeinanderfolgende Doppelte entfernt)."""
    usable = [s for s in chord_segments if str(s.get("chord", "")) not in {"", "N.C."}]
    result = []
    for start, end, text in lyrics:
        active = []
        for segment in usable:
            s_start = float(segment.get("start_seconds", 0.0))
            s_end = float(segment.get("end_seconds", s_start))
            if s_start < end and s_end > start:
                name = str(segment["chord"])
                if not active or active[-1] != name:
                    active.append(name)
        result.append((" ".join(active), text))
    return result


def _format_time(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def _inventory(song_dir: Path) -> list[tuple[str, int]]:
    items = []
    for path in sorted(song_dir.rglob("*")):
        if path.is_file() and "_working" not in path.parts and not path.name.startswith("Songblatt"):
            try:
                items.append((str(path.relative_to(song_dir)).replace("\\", "/"), path.stat().st_size))
            except OSError:
                continue
    return items


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def build_song_report(song_dir: str | Path, *, title: str, source_path: str | Path | None = None,
                      analysis: dict[str, Any] | None = None, tasks: list[str] | None = None,
                      errors: list[str] | None = None) -> dict[str, Path]:
    """Schreibe ``Songblatt.html`` und ``Songblatt.md`` in den Songordner."""
    song_dir = Path(song_dir)
    song_dir.mkdir(parents=True, exist_ok=True)
    analysis = analysis or {}
    segments = list(analysis.get("chord_segments") or [])

    lyrics_text, srt_entries = "", []
    for txt in sorted(song_dir.rglob("*_transkript.txt")):
        lyrics_text = txt.read_text(encoding="utf-8", errors="replace").strip()
        break
    for srt in sorted(song_dir.rglob("*_transkript.srt")):
        srt_entries = parse_srt(srt.read_text(encoding="utf-8", errors="replace"))
        break
    lead_sheet = chords_over_lyrics(srt_entries, segments) if srt_entries and segments else []

    facts = [
        ("Tempo", f"{analysis['bpm']} BPM" if analysis.get("bpm") else "–"),
        ("Taktart", str(analysis.get("meter") or "–")),
        ("Tonart", str(analysis.get("key") or "–")),
        ("Dauer", _format_time(float(analysis["duration_seconds"])) if analysis.get("duration_seconds") else "–"),
    ]
    progression = " → ".join(analysis.get("chord_progression") or []) or "nicht verfügbar"
    files = _inventory(song_dir)
    created = datetime.now().strftime("%d.%m.%Y %H:%M")
    esc = html.escape

    # ---- Markdown ----
    md = [f"# {title}", "", f"*Erstellt mit {APP_NAME} {APP_VERSION} am {created}*", ""]
    if source_path:
        md += [f"Quelle: `{Path(source_path).name}`", ""]
    md += ["## Musikalische Eckdaten", ""] + [f"- **{k}:** {v}" for k, v in facts]
    md += [f"- **Akkordfolge:** {progression}", ""]
    if lead_sheet:
        md += ["## Liedblatt (Akkorde über Text)", ""]
        for chords, line in lead_sheet:
            md += [f"`{chords or ' '}`", line, ""]
    elif lyrics_text:
        md += ["## Liedtext", "", lyrics_text, ""]
    if tasks:
        md += ["## Durchgeführte Schritte", ""] + [f"- {t}" for t in tasks] + [""]
    if errors:
        md += ["## Hinweise / Fehler", ""] + [f"- {e}" for e in errors] + [""]
    md += ["## Dateien", ""] + [f"- `{name}` ({_human_size(size)})" for name, size in files]
    md_path = song_dir / "Songblatt.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---- HTML (CI-Farben, ohne externe Ressourcen) ----
    def block(heading: str, body: str) -> str:
        return f"<section><h2>{esc(heading)}</h2>{body}</section>"

    parts = [block("Musikalische Eckdaten",
                   "<div class='facts'>" + "".join(
                       f"<div class='fact'><span>{esc(k)}</span><strong>{esc(v)}</strong></div>" for k, v in facts)
                   + f"</div><p class='muted'>Akkordfolge: {esc(progression)}</p>")]
    if lead_sheet:
        rows = "".join(f"<div class='row'><div class='chords'>{esc(c) or '&nbsp;'}</div><div>{esc(t)}</div></div>"
                       for c, t in lead_sheet)
        parts.append(block("Liedblatt (Akkorde über Text)", f"<div class='lead'>{rows}</div>"))
    elif lyrics_text:
        parts.append(block("Liedtext", f"<pre>{esc(lyrics_text)}</pre>"))
    if tasks:
        parts.append(block("Durchgeführte Schritte", "<ul>" + "".join(f"<li>{esc(t)}</li>" for t in tasks) + "</ul>"))
    if errors:
        parts.append(block("Hinweise / Fehler", "<ul class='warn'>" + "".join(f"<li>{esc(e)}</li>" for e in errors) + "</ul>"))
    parts.append(block("Dateien", "<table>" + "".join(
        f"<tr><td>{esc(n)}</td><td class='r'>{esc(_human_size(s))}</td></tr>" for n, s in files) + "</table>"))
    page = f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} – Songblatt</title>
<style>
:root{{--bg:#090E16;--panel:#121D2B;--border:#26384D;--text:#F1F5FA;--muted:#9AABBE;--blue:#1678D3;--cyan:#22C9E8;--orange:#E8A34A}}
@media print{{:root{{--bg:#fff;--panel:#fff;--border:#ccc;--text:#111;--muted:#555;--cyan:#0a6fa0}}}}
body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 "Segoe UI",system-ui,sans-serif}}
main{{max-width:900px;margin:0 auto;padding:32px 20px}}
h1{{margin:0 0 4px}} h2{{color:var(--cyan);font-size:15px;letter-spacing:.08em;text-transform:uppercase;margin:0 0 12px}}
section{{background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:18px 20px;margin:16px 0}}
.muted{{color:var(--muted)}} .facts{{display:flex;gap:12px;flex-wrap:wrap}}
.fact{{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:10px 16px;min-width:120px}}
.fact span{{display:block;color:var(--muted);font-size:12px}} .fact strong{{font-size:18px}}
.row{{margin:10px 0}} .chords{{color:var(--cyan);font:600 14px Consolas,monospace;min-height:1.2em;white-space:pre}}
pre{{white-space:pre-wrap;font:inherit}} table{{width:100%;border-collapse:collapse}}
td{{padding:4px 0;border-bottom:1px solid var(--border)}} td.r{{text-align:right;color:var(--muted);white-space:nowrap}}
ul.warn li{{color:var(--orange)}}
</style></head><body><main><h1>{esc(title)}</h1>
<p class="muted">Erstellt mit {esc(APP_NAME)} {esc(APP_VERSION)} · {esc(created)}{(' · Quelle: ' + esc(Path(source_path).name)) if source_path else ''}</p>
{''.join(parts)}</main></body></html>"""
    html_path = song_dir / "Songblatt.html"
    html_path.write_text(page, encoding="utf-8")
    return {"html": html_path, "markdown": md_path}
