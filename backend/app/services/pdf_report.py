"""Unicode/Indic-script PDF incident report generator using headless Edge (HarfBuzz shaping)."""

from __future__ import annotations

import html
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

EDGE_PATHS = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
)


def _normalize_speaker_label(label: Optional[str], idx: int) -> str:
    """Ensure speaker labels never expose real identities (always Speaker 1, Speaker 2, ...)."""
    raw = (label or "").strip()
    m = re.match(r"^Speaker\s+(\d+)$", raw, re.IGNORECASE)
    if m:
        return f"Speaker {m.group(1)}"
    return f"Speaker {idx + 1}"


def build_incident_report_html(
    *,
    incident_id: str,
    reference_code: str,
    recording_ref: str,
    created_at_iso: str,
    category_name: str,
    category_code: str,
    priority: str,
    why_flagged: str,
    start_time_sec: float,
    end_time_sec: float,
    segments: List[Dict[str, Any]],
    excerpt: str,
    translation: str,
    officer_decision: str,
    officer_name: str,
    officer_remarks: str,
) -> str:
    """Render institutional incident report HTML with full Kannada/Hindi Unicode support."""
    esc = html.escape
    if segments:
        seg_rows = "\n".join(
            f"<tr>"
            f"<td class='mono'>{s['start_time_sec']:.1f}s - {s['end_time_sec']:.1f}s</td>"
            f"<td>{esc(_normalize_speaker_label(s.get('speaker_label'), i))}</td>"
            f"<td>{esc(str(s.get('language_label') or s.get('language_code') or ''))}</td>"
            f"<td>{esc(str(s.get('text') or ''))}</td>"
            f"</tr>"
            for i, s in enumerate(segments)
        )
    else:
        seg_rows = (
            f"<tr>"
            f"<td class='mono'>{start_time_sec:.1f}s - {end_time_sec:.1f}s</td>"
            f"<td>Speaker 1</td>"
            f"<td>-</td>"
            f"<td>{esc(excerpt)}</td>"
            f"</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>PRISON360 Incident Report - {esc(reference_code)}</title>
<style>
  @page {{ size: A4; margin: 16mm; }}
  body {{
    font-family: "Nirmala UI", "Segoe UI", Arial, sans-serif;
    color: #17231D;
    font-size: 11pt;
    line-height: 1.45;
  }}
  .header {{
    border-bottom: 2px solid #064E32;
    padding-bottom: 8px;
    margin-bottom: 14px;
  }}
  .brand {{ font-size: 10pt; font-weight: 700; color: #064E32; letter-spacing: 0.08em; text-transform: uppercase; }}
  h1 {{ font-size: 16pt; margin: 4px 0 0 0; color: #064E32; }}
  .meta-grid {{
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 14px;
  }}
  .meta-grid td {{
    border: 1px solid #E2E8E3;
    padding: 6px 8px;
    vertical-align: top;
    font-size: 10pt;
  }}
  .meta-label {{ font-weight: 700; width: 24%; background: #F7F9F7; color: #064E32; }}
  .mono {{ font-family: Consolas, monospace; font-size: 9.5pt; }}
  h2 {{ font-size: 12pt; color: #064E32; margin: 14px 0 6px 0; border-bottom: 1px solid #E2E8E3; padding-bottom: 3px; }}
  .box {{ border: 1px solid #E2E8E3; background: #F7F9F7; padding: 8px 10px; border-radius: 4px; }}
  table.transcript {{ width: 100%; border-collapse: collapse; margin-top: 6px; }}
  table.transcript th, table.transcript td {{
    border: 1px solid #E2E8E3;
    padding: 6px 8px;
    text-align: left;
    font-size: 10pt;
  }}
  table.transcript th {{ background: #064E32; color: #FFFFFF; font-size: 9pt; text-transform: uppercase; }}
  .note {{
    margin-top: 16px;
    padding: 8px 10px;
    border: 1px solid #FDE68A;
    background: #FFFBEB;
    color: #92400E;
    font-size: 9.5pt;
    font-weight: 600;
  }}
</style>
</head>
<body>
  <div class="header">
    <div class="brand">PRISON360 · Voice Intelligence &amp; Review Record</div>
    <h1>Incident Report: {esc(reference_code)}</h1>
  </div>

  <table class="meta-grid">
    <tr><td class="meta-label">Incident ID</td><td class="mono">{esc(reference_code)} ({esc(incident_id)})</td></tr>
    <tr><td class="meta-label">Recording ID</td><td class="mono">{esc(recording_ref)}</td></tr>
    <tr><td class="meta-label">Date &amp; Time</td><td class="mono">{esc(created_at_iso)}</td></tr>
    <tr><td class="meta-label">Category</td><td>{esc(category_name)} ({esc(category_code)})</td></tr>
    <tr><td class="meta-label">Priority</td><td>{esc(priority)}</td></tr>
    <tr><td class="meta-label">Flagged Timestamps</td><td class="mono">{start_time_sec:.2f}s – {end_time_sec:.2f}s</td></tr>
    <tr><td class="meta-label">Why flagged?</td><td>{esc(why_flagged)}</td></tr>
    <tr><td class="meta-label">Officer Decision</td><td>{esc(officer_decision)}</td></tr>
    <tr><td class="meta-label">Officer Name</td><td>{esc(officer_name)}</td></tr>
    <tr><td class="meta-label">Officer Remarks</td><td>{esc(officer_remarks)}</td></tr>
  </table>

  <h2>Original Transcript</h2>
  <table class="transcript">
    <thead>
      <tr><th>Timestamp</th><th>Voice</th><th>Language</th><th>Transcript</th></tr>
    </thead>
    <tbody>
      {seg_rows}
    </tbody>
  </table>

  <h2>Translation</h2>
  <div class="box">{esc(translation)}</div>

  <div class="note">
    AI suggestion; verified status is the officer's decision shown above.
  </div>
</body>
</html>"""


def render_html_to_pdf(html_content: str) -> bytes:
    """Render HTML to PDF bytes using headless Edge/Chrome for proper Indic shaping."""
    browser = next((p for p in EDGE_PATHS if p.is_file()), None)
    if browser is None:
        raise RuntimeError("Headless Edge/Chrome not found for Unicode PDF rendering.")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        html_path = tmp / "report.html"
        pdf_path = tmp / "report.pdf"
        html_path.write_text(html_content, encoding="utf-8")

        profile_dir = tmp / "edge_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(browser),
            "--headless=new",
            f"--user-data-dir={profile_dir}",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        if not pdf_path.is_file():
            raise RuntimeError("PDF output file was not generated.")
        return pdf_path.read_bytes()
