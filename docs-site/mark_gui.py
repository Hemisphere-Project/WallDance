#!/usr/bin/env python3
"""Mark the interface elements of the technician's documents (docs/REDACTION_FR.md §5).

Every code span whose text is a control the régisseur clicks or presses (a button, a tab, a checkbox, a field,
a list, a key) is written <kbd>`…`</kbd>; a <style> block after the page's title draws <kbd> as a button, on
the site (Material) and in the PDF (pandoc + Chromium, SCIMER tools/md2pdf). Messages, status words (`OK`,
`FAIL`), readouts (`FPS:`) and window titles stay plain code spans. HTML comments (the citations) are never
touched; a span already marked is left as it is, so the script can run again after any edit.

  docs-site/mark_gui.py docs/GUIDE_OPERATEUR_FR.md [more.md ...] [--check]

--check: write nothing; list the spans it would mark and exit 1 if there are any (a page left unmarked).
A new control in the app: add its label to LABELS below.
"""
import re
import sys

LABELS = {
    # tabs and the phase rail
    "1 Rig", "2 Calibrate", "3 Live", "Advanced", "Advanced  (numeric knobs)",
    "1 - Rig & Frame", "2 - Calibrate (empty wall)", "6 - Go Live",
    # buttons
    "CALIBRATE", "CANCEL", "RUN", "STANDBY", "A DANCER, 10 s", "Check readiness", "Try other settings",
    "Save to project", "Keep this session only", "Keep and save", "Cancel - put back", "Close",
    "Apply", "Apply …", "Apply x @ 1920 x 1056", "Dismiss", "Cancel swipe",
    "LIVE", "LIVE (camera)", "REC", "IMPORT", "ISSUE",
    "Launch", "New", "Create", "Cancel", "Rename", "Delete",
    "Use it", "Edit", "Clear all", "Reset", "Capture empty wall", "Rebuild TRT", "Build TensorRT (5-10 min)", "Use PyTorch",
    "Enable", "Mirror", "Rotate", "J'ai lu", "Keep local version", "Phone Monitor", "Phone monitor",
    # checkboxes
    "Enable OSC", "Enable ROI", "Use empty wall", "Allow remote control during RUN",
    "Smart hold (earned, none at exits)", "Ignore static figures",
    # fields, sliders, lists, panels the régisseur sets
    "Max dancers", "Markers", "Ropes", "Region of Interest", "Exclusion Mask", "Drops <-> Ghosts", "Hold (s)", "Stability",
    "Detection", "Gap bridging", "Dancer IDs", "IR belt", "Enhancement", "OSC", "Input", "Model", "Rig sheet",
    "Target Address", "Project:", "Config version", "Send /dancer/state",
    "Auto:", "Auto: off", "Auto: suggest", "Auto: switch",
    # keys
    "Ctrl+S", "Ctrl+Shift+E", "Save config (Ctrl+S)",
}

STYLE_MARK = "wd-gui"
STYLE = ('<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ '
         '.md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;'
         'color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;'
         'box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}'
         '.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;'
         'box-shadow:none}</style>')

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
SPAN_RE = re.compile(r"`([^`\n]+)`")          # spans paired left to right, as Markdown pairs them


def mark_text(text):
    """Return (new_text, [marked spans]); comments left untouched."""
    out, marked, pos = [], [], 0
    for m in COMMENT_RE.finditer(text):
        out.append(_mark(text[pos:m.start()], marked))
        out.append(m.group(0))
        pos = m.end()
    out.append(_mark(text[pos:], marked))
    return "".join(out), marked


def _mark(chunk, marked):
    def rep(m):
        s = m.string
        done = s.endswith("<kbd>", 0, m.start()) and s.startswith("</kbd>", m.end())
        if m.group(1) in LABELS and not done:
            marked.append(m.group(1))
            return f"<kbd>`{m.group(1)}`</kbd>"
        return m.group(0)
    return SPAN_RE.sub(rep, chunk)


def with_style(text):
    lines = text.split("\n")
    lines = [ln for ln in lines if not (ln.startswith("<style>") and STYLE_MARK in ln)]
    for i, ln in enumerate(lines):
        if ln.startswith("# "):
            return "\n".join(lines[:i + 1] + ["", STYLE] + lines[i + 1:])
    return "\n".join([STYLE, ""] + lines)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    todo = 0
    for path in args:
        text = open(path, encoding="utf-8").read()
        new, marked = mark_text(text)
        styled = STYLE_MARK in text
        if check:
            todo += len(marked) + (0 if styled else 1)
            print(f"{path}: {len(marked)} span(s) to mark{'' if styled else ', no style block'}")
            continue
        new = with_style(new)
        if new != text:
            open(path, "w", encoding="utf-8").write(new)
        print(f"{path}: {len(marked)} span(s) marked")
    sys.exit(1 if check and todo else 0)


if __name__ == "__main__":
    main()
