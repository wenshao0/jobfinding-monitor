from __future__ import annotations

import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote_plus, urlparse
from email.parser import BytesParser
from email.policy import default as email_policy

from jobfinding.config import AppPaths
from jobfinding.intake import load_profile_submission, save_profile_submission
from jobfinding.monitoring import MonitoringService


def _escape(value: Any) -> str:
    return html.escape(str(value or ""))


def _multiline_items(items: list[str], empty: str) -> str:
    if not items:
        return f"<li class='empty'>{_escape(empty)}</li>"
    return "".join(f"<li>{_escape(item)}</li>" for item in items)


def render_dashboard(
    profile_form: dict[str, Any],
    dashboard: dict[str, Any],
    flash: str | None = None,
    flash_error: str | None = None,
) -> str:
    monitor = dashboard["monitor"]
    latest_run = dashboard["latest_run"]
    result_counts = dashboard["result_counts"]
    results = dashboard["results"]
    suggestions = dashboard["resume_suggestions"]
    known_title_count = len(
        [item for item in profile_form.get("target_titles", "").splitlines() if item.strip()]
    )
    known_skill_count = len(
        [item for item in profile_form.get("skills", "").splitlines() if item.strip()]
    )
    known_domain_count = len(
        [item for item in profile_form.get("preferred_domains", "").splitlines() if item.strip()]
    )
    update_count = len(profile_form.get("daily_updates_history", []))

    result_cards = []
    for result in results:
        recommendation_class = {
            "apply": "pill-apply",
            "save": "pill-save",
            "skip": "pill-skip",
        }.get(result["recommendation"], "pill-neutral")
        apply_link = (
            f"<a class='button secondary' href='{_escape(result['canonical_url'])}' target='_blank' rel='noreferrer'>Apply</a>"
            if result["canonical_url"]
            else "<span class='button secondary disabled'>No link</span>"
        )
        result_cards.append(
            f"""
            <article class="result-card">
              <div class="result-head compact">
                <div>
                  <p class="eyebrow">{_escape(result["source_type"])} source</p>
                  <h3>{_escape(result["title"])}</h3>
                  <p class="muted">{_escape(result["employer_name"])}</p>
                  <p class="description">{_escape(result["description_short"])}</p>
                </div>
                <div class="score-stack">
                  <span class="pill {recommendation_class}">{_escape(result["recommendation"]).upper()}</span>
                  <strong>{_escape(result["match_percent"])}% match</strong>
                  <span>{_escape(result["confidence_percent"])}% confidence</span>
                  <span>{_escape(result["success_rate_percent"])}% success estimate</span>
                  <span>{'Revise resume' if result["resume_revision_needed"] else 'Resume looks usable'}</span>
                </div>
              </div>
              <div class="actions">{apply_link}</div>
              <details class="job-details">
                <summary>View details</summary>
                <div class="detail-grid">
                  <section>
                    <h4>Why it matches</h4>
                    <ul>{_multiline_items(result["reasons"], "No reasons yet.")}</ul>
                  </section>
                  <section>
                    <h4>Gaps</h4>
                    <ul>{_multiline_items(result["soft_gaps"], "No major soft gaps detected.")}</ul>
                  </section>
                  <section>
                    <h4>Blockers</h4>
                    <ul>{_multiline_items(result["hard_blockers"], "No hard blockers detected.")}</ul>
                  </section>
                </div>
              </details>
            </article>
            """
        )

    latest_text = "No runs yet."
    if latest_run:
        latest_text = (
            f"Latest run #{_escape(latest_run['run_id'])} at {_escape(latest_run['created_at'])} "
            f"with {_escape(latest_run['result_count'])} ranked opportunities."
        )

    flash_messages = []
    if flash:
        flash_messages.append(f"<div class='flash success'>{_escape(flash)}</div>")
    if flash_error:
        flash_messages.append(f"<div class='flash warning'>{_escape(flash_error)}</div>")
    flash_markup = "".join(flash_messages)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Jobfinding Monitor</title>
  <style>
    :root {{
      --bg: #f7f2e9;
      --ink: #182126;
      --muted: #57656e;
      --panel: rgba(255, 250, 242, 0.88);
      --line: rgba(24, 33, 38, 0.14);
      --accent: #0f766e;
      --accent-2: #c2410c;
      --shadow: 0 18px 48px rgba(24, 33, 38, 0.12);
      --font-head: Georgia, "Times New Roman", serif;
      --font-body: "Trebuchet MS", "Segoe UI", sans-serif;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--ink);
      font-family: var(--font-body);
      background:
        radial-gradient(circle at top left, rgba(15, 118, 110, 0.18), transparent 30%),
        radial-gradient(circle at top right, rgba(194, 65, 12, 0.12), transparent 32%),
        linear-gradient(180deg, #fbf7f0, var(--bg));
    }}
    a {{ color: inherit; }}
    .shell {{ width: min(1200px, calc(100vw - 32px)); margin: 0 auto; padding: 28px 0 64px; }}
    .hero {{
      background: linear-gradient(135deg, rgba(255,255,255,0.82), rgba(248,240,228,0.88));
      border: 1px solid var(--line);
      border-radius: 28px;
      box-shadow: var(--shadow);
      padding: 28px;
      display: grid;
      gap: 18px;
    }}
    .hero h1, h2, h3, h4 {{ font-family: var(--font-head); margin: 0; }}
    .hero-grid, .content-grid {{ display: grid; gap: 20px; }}
    .hero-grid {{ grid-template-columns: 1.5fr 1fr; }}
    .content-grid {{ grid-template-columns: 1fr; margin-top: 20px; align-items: start; }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 24px;
      box-shadow: var(--shadow);
      padding: 22px;
    }}
    .stats {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }}
    .stat {{
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 14px;
      background: rgba(255,255,255,0.7);
    }}
    .eyebrow, .muted, .mono {{ color: var(--muted); }}
    .eyebrow {{ font-size: 0.8rem; letter-spacing: 0.08em; text-transform: uppercase; }}
    .mono {{ font-family: "SFMono-Regular", Consolas, monospace; font-size: 0.85rem; }}
    form {{ display: grid; gap: 14px; }}
    .field-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
    label {{ display: grid; gap: 6px; font-size: 0.95rem; }}
    input, textarea {{
      width: 100%;
      border: 1px solid rgba(24, 33, 38, 0.2);
      border-radius: 14px;
      padding: 12px 14px;
      font: inherit;
      background: rgba(255,255,255,0.92);
      color: var(--ink);
    }}
    select {{
      width: 100%;
      border: 1px solid rgba(24, 33, 38, 0.2);
      border-radius: 14px;
      padding: 12px 14px;
      font: inherit;
      background: rgba(255,255,255,0.92);
      color: var(--ink);
    }}
    textarea {{ min-height: 120px; resize: vertical; }}
    .short textarea {{ min-height: 84px; }}
    .checkbox {{ display: flex; align-items: center; gap: 10px; }}
    .checkbox input {{ width: auto; }}
    .button {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      border-radius: 999px;
      border: none;
      padding: 11px 18px;
      font: inherit;
      text-decoration: none;
      cursor: pointer;
      background: var(--accent);
      color: white;
      min-height: 42px;
    }}
    .button.secondary {{ background: rgba(24, 33, 38, 0.08); color: var(--ink); }}
    .button.disabled {{ pointer-events: none; opacity: 0.5; }}
    .button-row {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .flash {{
      border-radius: 16px;
      padding: 12px 14px;
      border: 1px solid var(--line);
      font-weight: 600;
    }}
    .flash.success {{ background: rgba(15, 118, 110, 0.12); }}
    .flash.warning {{ background: rgba(194, 65, 12, 0.12); }}
    .result-list, .source-list, .suggestion-list {{ display: grid; gap: 14px; }}
    .result-card, .source-card {{
      border: 1px solid var(--line);
      border-radius: 20px;
      padding: 16px;
      background: rgba(255,255,255,0.76);
    }}
    .description {{
      margin: 8px 0 0;
      color: var(--muted);
      line-height: 1.45;
    }}
    .memory-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-top: 20px;
    }}
    .memory-chip {{
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 14px;
      background: rgba(255,255,255,0.66);
    }}
    .mode-switch {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin: 12px 0 18px;
    }}
    .mode-tab {{
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.7);
      color: var(--ink);
      border-radius: 999px;
      padding: 10px 14px;
      font: inherit;
      cursor: pointer;
    }}
    .mode-tab.active {{
      background: var(--accent);
      color: white;
      border-color: transparent;
    }}
    .mode-panel {{
      display: none;
      border: 1px solid var(--line);
      border-radius: 20px;
      padding: 18px;
      background: rgba(255,255,255,0.58);
    }}
    .mode-panel.active {{ display: grid; gap: 14px; }}
    .mode-panel p {{ margin: 0; }}
    details {{
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 12px 14px;
      background: rgba(255,255,255,0.55);
    }}
    summary {{
      cursor: pointer;
      font-weight: 600;
    }}
    .current-state {{
      padding: 12px 14px;
      border-radius: 16px;
      background: rgba(15, 118, 110, 0.08);
      border: 1px solid rgba(15, 118, 110, 0.16);
    }}
    .result-head {{ display: flex; justify-content: space-between; gap: 14px; }}
    .result-head.compact {{ align-items: start; }}
    .score-stack {{ display: grid; gap: 4px; text-align: right; align-content: start; }}
    .pill {{
      border-radius: 999px;
      padding: 6px 10px;
      font-size: 0.8rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }}
    .pill-apply {{ background: rgba(15, 118, 110, 0.18); }}
    .pill-save {{ background: rgba(180, 83, 9, 0.18); }}
    .pill-skip {{ background: rgba(127, 29, 29, 0.14); }}
    .pill-neutral {{ background: rgba(24, 33, 38, 0.1); }}
    .actions {{ margin: 14px 0; }}
    .job-details {{
      margin-top: 8px;
      padding: 10px 12px;
      border: 1px solid var(--line);
      border-radius: 16px;
      background: rgba(255,255,255,0.56);
    }}
    .detail-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }}
    ul {{ margin: 0; padding-left: 18px; }}
    li + li {{ margin-top: 6px; }}
    .empty {{ color: var(--muted); }}
    .footer-note {{ margin-top: 18px; color: var(--muted); font-size: 0.92rem; }}
    @media (max-width: 900px) {{
      .hero-grid, .content-grid, .field-grid, .detail-grid, .memory-grid {{ grid-template-columns: 1fr; }}
      .score-stack {{ text-align: left; }}
      .result-head {{ flex-direction: column; }}
    }}
  </style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <div>
        <p class="eyebrow">Local-first monitoring</p>
        <h1>Jobfinding Monitor</h1>
        <p>Use this as an ongoing updater, not a giant setup form. Upload a resume, add a quick update, or edit the structured profile only when you need to.</p>
      </div>
      {flash_markup}
      <div class="hero-grid">
        <section class="panel">
          <h2>Monitor Status</h2>
          <div class="stats">
            <div class="stat">
              <p class="eyebrow">Last run</p>
              <strong>{_escape(monitor.get("last_run_at") or "Not run yet")}</strong>
            </div>
            <div class="stat">
              <p class="eyebrow">Next scheduled run</p>
              <strong>{_escape(monitor.get("next_run_at") or "Pending")}</strong>
            </div>
            <div class="stat">
              <p class="eyebrow">Results in latest run</p>
              <strong>{_escape(monitor.get("last_result_count") or 0)}</strong>
            </div>
            <div class="stat">
              <p class="eyebrow">Latest summary</p>
              <strong>{_escape(latest_text)}</strong>
            </div>
            <div class="stat">
              <p class="eyebrow">Good matches</p>
              <strong>{_escape(result_counts.get("high_match", 0))}</strong>
            </div>
            <div class="stat">
              <p class="eyebrow">Apply / Save</p>
              <strong>{_escape(result_counts.get("apply", 0))} / {_escape(result_counts.get("save", 0))}</strong>
            </div>
          </div>
          <p class="footer-note">The scheduler runs locally inside this app every 4 hours. If the app is not running, no monitor pass occurs.</p>
          <form method="post" action="/run-now">
            <div class="button-row">
              <button class="button" type="submit">Run Monitor Now</button>
            </div>
          </form>
          <p class="footer-note">{_escape(monitor.get("last_error") or "")}</p>
        </section>
        <section class="panel">
          <h2>Resume Suggestions</h2>
          <div class="suggestion-list">
            <ul>{_multiline_items(suggestions, "Suggestions will appear after your first run.")}</ul>
          </div>
          <p class="footer-note">Success estimates are heuristic. They reflect fit, confidence, blockers, and gaps, not guaranteed outcomes.</p>
        </section>
      </div>
      <div class="memory-grid">
        <div class="memory-chip">
          <p class="eyebrow">Known profile</p>
          <strong>{_escape(profile_form.get("name", "") or "Not saved yet")}</strong>
          <p class="muted">{_escape(profile_form.get("headline", "") or "Upload a resume or add a quick update to get started.")}</p>
        </div>
        <div class="memory-chip">
          <p class="eyebrow">Target titles</p>
          <strong>{known_title_count}</strong>
          <p class="muted">Stored targets</p>
        </div>
        <div class="memory-chip">
          <p class="eyebrow">Skills</p>
          <strong>{known_skill_count}</strong>
          <p class="muted">Structured skills</p>
        </div>
        <div class="memory-chip">
          <p class="eyebrow">Domains and updates</p>
          <strong>{known_domain_count} / {update_count}</strong>
          <p class="muted">Domains / quick updates</p>
        </div>
      </div>
    </section>

    <section class="content-grid">
      <section class="panel">
        <h2>Update Your Profile</h2>
        <p class="muted">Choose one small action. The app keeps what it already knows and updates only the fields you touch.</p>
        <div class="mode-switch">
          <button class="mode-tab active" type="button" data-mode-target="upload-resume">Upload Resume</button>
          <button class="mode-tab" type="button" data-mode-target="quick-update">Quick Update</button>
          <button class="mode-tab" type="button" data-mode-target="edit-profile">Edit Details</button>
        </div>

        <form class="mode-panel active" data-mode-panel="upload-resume" method="post" action="/profile" enctype="multipart/form-data">
          <input type="hidden" name="intake_mode" value="upload_resume">
          <div class="current-state">
            <strong>Current resume upload:</strong> {_escape(profile_form.get("resume_upload_name", "") or "None yet")}
          </div>
          <p>Use this when you just want to upload a new resume PDF or text file. The rest of your profile stays as-is.</p>
          <label>Resume PDF or text file
            <input name="resume_file" type="file" accept=".pdf,.txt,.md,.rtf" required>
          </label>
          <div class="button-row">
            <button class="button" type="submit">Upload Resume</button>
          </div>
        </form>

        <form class="mode-panel" data-mode-panel="quick-update" method="post" action="/profile" enctype="multipart/form-data">
          <input type="hidden" name="intake_mode" value="quick_update">
          <p>Use this for small updates after new work, new interests, or a shift in your target roles.</p>
          <label>What changed?
            <textarea name="daily_update_text" placeholder="Example: I finished a housing memo and now want more public-interest data roles."></textarea>
          </label>
          <label>Optional work sample text
            <textarea name="work_sample_text" placeholder="Paste a new work sample or summary if you want this update to influence matching."></textarea>
          </label>
          <label>Optional work sample file
            <input name="work_sample_file" type="file" accept=".pdf,.txt,.md,.rtf">
          </label>
          <label>Optional work sample title
            <input name="work_sample_title" placeholder="Housing analysis memo">
          </label>
          <div class="button-row">
            <button class="button" type="submit">Save Update</button>
          </div>
        </form>

        <form class="mode-panel" data-mode-panel="edit-profile" method="post" action="/profile" enctype="multipart/form-data">
          <input type="hidden" name="intake_mode" value="edit_profile">
          <input type="hidden" name="remote_ok_present" value="1">
          <div class="field-grid">
            <label>Name
              <input name="name" value="{_escape(profile_form.get("name", ""))}">
            </label>
            <label>Headline
              <input name="headline" value="{_escape(profile_form.get("headline", ""))}">
            </label>
            <label>Years of experience
              <input name="years_experience" type="number" step="0.5" value="{_escape(profile_form.get("years_experience", 0))}">
            </label>
            <label class="checkbox"><input type="checkbox" name="remote_ok" {"checked" if profile_form.get("remote_ok", False) else ""}> Remote-friendly</label>
          </div>
          <div class="field-grid short">
            <label>Target titles
              <textarea name="target_titles">{_escape(profile_form.get("target_titles", ""))}</textarea>
            </label>
            <label>Target keywords
              <textarea name="target_keywords">{_escape(profile_form.get("target_keywords", ""))}</textarea>
            </label>
            <label>Skills
              <textarea name="skills">{_escape(profile_form.get("skills", ""))}</textarea>
            </label>
            <label>Preferred domains
              <textarea name="preferred_domains">{_escape(profile_form.get("preferred_domains", ""))}</textarea>
            </label>
          </div>
          <details>
            <summary>Advanced preferences</summary>
            <div class="field-grid short" style="margin-top: 14px;">
              <label>Location preferences
                <textarea name="location_preferences">{_escape(profile_form.get("location_preferences", ""))}</textarea>
              </label>
              <label>Work authorizations
                <textarea name="work_authorizations">{_escape(profile_form.get("work_authorizations", ""))}</textarea>
              </label>
              <label>Notes
                <textarea name="notes">{_escape(profile_form.get("notes", ""))}</textarea>
              </label>
              <label>Applied jobs history
                <textarea name="application_history_text" placeholder="Paste past applied jobs here to teach the tool your target role patterns.">{_escape(profile_form.get("application_history_text", ""))}</textarea>
              </label>
              <label>Resume text
                <textarea name="resume_text">{_escape(profile_form.get("resume_text", ""))}</textarea>
              </label>
            </div>
          </details>
          <div class="button-row">
            <button class="button" type="submit">Save Details</button>
          </div>
        </form>
      </section>

    </section>

    <section class="panel" style="margin-top: 20px;">
      <h2>Ranked Opportunities</h2>
      <div class="result-list">
        {"".join(result_cards) or "<p class='empty'>No results yet. Save your profile, add a source export, and run the monitor.</p>"}
      </div>
    </section>
  </main>
  <script>
    const tabs = Array.from(document.querySelectorAll('[data-mode-target]'));
    const panels = Array.from(document.querySelectorAll('[data-mode-panel]'));
    function activateMode(mode) {{
      tabs.forEach((tab) => tab.classList.toggle('active', tab.dataset.modeTarget === mode));
      panels.forEach((panel) => panel.classList.toggle('active', panel.dataset.modePanel === mode));
    }}
    tabs.forEach((tab) => {{
      tab.addEventListener('click', () => activateMode(tab.dataset.modeTarget));
    }});
  </script>
</body>
</html>"""


class JobfindingHandler(BaseHTTPRequestHandler):
    app_paths: AppPaths
    monitoring_service: MonitoringService

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/":
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return
        query = parse_qs(parsed.query)
        self._render_home(
            flash=query.get("flash", [None])[0],
            flash_error=query.get("error", [None])[0],
        )

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        form, files = self._read_form_payload()

        try:
            if parsed.path == "/profile":
                intake_mode = form.get("intake_mode", "edit_profile")
                warnings = save_profile_submission(self.app_paths, form, files)
                flash = {
                    "upload_resume": "Resume uploaded",
                    "quick_update": "Quick update saved",
                    "edit_profile": "Profile details saved",
                }.get(intake_mode, "Profile saved")
                if warnings:
                    self._redirect(f"/?error={quote_plus('; '.join(warnings))}&flash={quote_plus(flash)}")
                else:
                    self._redirect(f"/?flash={quote_plus(flash)}")
                return
            if parsed.path == "/run-now":
                _, error = self.monitoring_service.safe_run_now()
                if error:
                    self._redirect(f"/?error={quote_plus(error)}")
                else:
                    self._redirect("/?flash=Monitor+run+completed")
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
        except Exception as exc:
            message = quote_plus(str(exc))
            self._redirect(f"/?error={message}")

    def _render_home(self, flash: str | None = None, flash_error: str | None = None) -> None:
        profile_form = load_profile_submission(self.app_paths)
        dashboard = self.monitoring_service.dashboard_context()
        page = render_dashboard(profile_form, dashboard, flash, flash_error)
        body = page.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_form_payload(self) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
        content_type = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        if content_type.startswith("multipart/form-data"):
            return self._parse_multipart(body, content_type)
        form = {
            key: values[-1]
            for key, values in parse_qs(body.decode("utf-8"), keep_blank_values=True).items()
        }
        return form, {}

    def _parse_multipart(
        self, body: bytes, content_type: str
    ) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
        message = BytesParser(policy=email_policy).parsebytes(
            b"Content-Type: " + content_type.encode("utf-8") + b"\r\n\r\n" + body
        )
        form: dict[str, str] = {}
        files: dict[str, dict[str, Any]] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if not name:
                continue
            filename = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if filename:
                if payload:
                    files[name] = {
                        "filename": filename,
                        "content_type": part.get_content_type(),
                        "content": payload,
                    }
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                form[name] = payload.decode(charset)
            except UnicodeDecodeError:
                form[name] = payload.decode("utf-8", errors="ignore")
        return form, files

    def _redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        return


def serve(host: str, port: int, root: str | Path, interval_hours: int = 4) -> None:
    paths = AppPaths.from_root(root)
    service = MonitoringService(paths, interval_seconds=interval_hours * 60 * 60)
    service.start()

    class Handler(JobfindingHandler):
        app_paths = paths
        monitoring_service = service

    server = ThreadingHTTPServer((host, port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
        server.server_close()


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run the local Jobfinding web monitor.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--root", default=".")
    parser.add_argument("--interval-hours", type=int, default=4)
    args = parser.parse_args()
    serve(args.host, args.port, args.root, args.interval_hours)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
