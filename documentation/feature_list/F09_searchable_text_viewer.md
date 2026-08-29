# F09 — Searchable text viewer component

## Status
Not implemented.

## Dependencies
- None. This is a standalone Streamlit custom component (CCv2 inline style).

## What this feature does

A read-only text viewer widget with a built-in search bar. Used in the Config page to display the Data Dictionary and Business Glossary in a readable, searchable format without requiring a full Python rerun on every keystroke.

Features:
- Search bar with real-time match highlighting
- Match counter ("3 / 12")
- Previous / Next navigation buttons
- Keyboard shortcuts: Enter (next), Shift+Enter (previous), Escape (clear)
- All navigation is fully client-side JavaScript — no Python rerun per keystroke
- Respects Streamlit's CSS variables for theme compatibility (dark mode, custom themes)

## Implementation

Create `src/searchable_text.py` with the full content below. This uses Streamlit's `st.components.v2.component()` API (CCv2 inline style — no external package, no build step).

```python
"""Searchable text viewer — CCv2 inline component.

Renders a read-only text block with a search bar, prev/next navigation,
and highlighted matches. All navigation is handled client-side (no Python
rerun needed per keypress or button click).

Public API
----------
searchable_text(text, *, height, key)
    Render the component. Returns None (read-only viewer).
"""

import streamlit as st

_HTML = """
<div id="root">
  <div id="toolbar">
    <input id="search" type="text" placeholder="Search…" autocomplete="off" spellcheck="false" />
    <span id="counter"></span>
    <button id="btn-prev" type="button" title="Previous match">&#8593;</button>
    <button id="btn-next" type="button" title="Next match">&#8595;</button>
    <button id="btn-clear" type="button" title="Clear search">&#x2715;</button>
  </div>
  <pre id="content"></pre>
</div>
"""

_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }

#root {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: var(--component-height, 420px);
  font-family: var(--st-font-family, sans-serif);
  background: var(--st-secondary-background-color, #f0f2f6);
  border: 1px solid var(--st-border-color, #ccc);
  border-radius: var(--st-base-radius, 4px);
  overflow: hidden;
}

#toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  background: var(--st-secondary-background-color, #f0f2f6);
  border-bottom: 1px solid var(--st-border-color, #ccc);
  flex-shrink: 0;
}

#search {
  flex: 1;
  min-width: 0;
  padding: 4px 8px;
  font-size: 0.85rem;
  border: 1px solid var(--st-border-color, #ccc);
  border-radius: var(--st-base-radius, 4px);
  background: var(--st-background-color, #fff);
  color: var(--st-text-color, #31333f);
  outline: none;
}

#search:focus {
  border-color: var(--st-primary-color, #ff4b4b);
}

#counter {
  font-size: 0.78rem;
  color: var(--st-text-color, #31333f);
  opacity: 0.6;
  white-space: nowrap;
  min-width: 60px;
  text-align: right;
}

button {
  flex-shrink: 0;
  padding: 3px 9px;
  font-size: 0.85rem;
  border: 1px solid var(--st-border-color, #ccc);
  border-radius: var(--st-base-radius, 4px);
  background: var(--st-background-color, #fff);
  color: var(--st-text-color, #31333f);
  cursor: pointer;
  line-height: 1.4;
}

button:hover {
  background: var(--st-primary-color, #ff4b4b);
  color: var(--st-background-color, #fff);
  border-color: var(--st-primary-color, #ff4b4b);
}

button:disabled {
  opacity: 0.35;
  cursor: default;
}

button:disabled:hover {
  background: var(--st-background-color, #fff);
  color: var(--st-text-color, #31333f);
  border-color: var(--st-border-color, #ccc);
}

#content {
  flex: 1;
  overflow-y: auto;
  overflow-x: auto;
  padding: 10px 14px;
  font-family: var(--st-code-font, monospace);
  font-size: 0.82rem;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--st-text-color, #31333f);
  background: var(--st-background-color, #fff);
}

mark {
  background: #ffe08a;
  color: inherit;
  border-radius: 2px;
  padding: 0 1px;
}

mark.current {
  background: var(--st-primary-color, #ff4b4b);
  color: var(--st-background-color, #fff);
}
"""

_JS = """
export default function (component) {
  const { parentElement, data } = component

  const root    = parentElement.querySelector("#root")
  const search  = parentElement.querySelector("#search")
  const counter = parentElement.querySelector("#counter")
  const btnPrev = parentElement.querySelector("#btn-prev")
  const btnNext = parentElement.querySelector("#btn-next")
  const btnClear= parentElement.querySelector("#btn-clear")
  const content = parentElement.querySelector("#content")
  if (!root || !search || !content) return

  if (data?.height) {
    root.style.setProperty("--component-height", data.height + "px")
  }

  const newText = data?.text ?? ""
  if (content.dataset.rawText !== newText) {
    content.dataset.rawText = newText
  }

  if (typeof root._matchIndex === "undefined") {
    root._matchIndex = 0
    root._matches    = []
  }

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
  }

  function escapeRegex(str) {
    return str.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\\\$&")
  }

  function highlight(term) {
    const raw = content.dataset.rawText || ""
    if (!term) {
      content.innerHTML = escapeHtml(raw)
      root._matches = []
      root._matchIndex = 0
      counter.textContent = ""
      btnPrev.disabled = true
      btnNext.disabled = true
      return
    }
    const re = new RegExp(escapeRegex(term), "gi")
    let match
    const positions = []
    while ((match = re.exec(raw)) !== null) {
      positions.push({ start: match.index, end: match.index + match[0].length, text: match[0] })
    }
    root._matches = positions
    if (root._matchIndex >= positions.length) root._matchIndex = 0

    let html = ""
    let cursor = 0
    positions.forEach((p, i) => {
      html += escapeHtml(raw.slice(cursor, p.start))
      const cls = i === root._matchIndex ? "current" : ""
      html += `<mark class="${cls}" data-idx="${i}">${escapeHtml(p.text)}</mark>`
      cursor = p.end
    })
    html += escapeHtml(raw.slice(cursor))
    content.innerHTML = html

    const total = positions.length
    counter.textContent = total === 0 ? "no matches" : `${root._matchIndex + 1} / ${total}`
    btnPrev.disabled = total === 0
    btnNext.disabled = total === 0
  }

  function scrollToCurrent() {
    const mark = content.querySelector(`mark[data-idx="${root._matchIndex}"]`)
    if (mark) mark.scrollIntoView({ block: "center", behavior: "smooth" })
  }

  function updateCurrentMark() {
    content.querySelectorAll("mark").forEach((m, i) => {
      m.className = i === root._matchIndex ? "current" : ""
    })
    const total = root._matches.length
    counter.textContent = total === 0 ? "no matches" : `${root._matchIndex + 1} / ${total}`
    scrollToCurrent()
  }

  const currentTerm = search.value
  highlight(currentTerm)
  if (currentTerm && root._matches.length > 0) scrollToCurrent()

  search.oninput = () => {
    root._matchIndex = 0
    highlight(search.value)
    if (root._matches.length > 0) scrollToCurrent()
  }

  search.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault()
      if (root._matches.length === 0) return
      if (e.shiftKey) {
        root._matchIndex = (root._matchIndex - 1 + root._matches.length) % root._matches.length
      } else {
        root._matchIndex = (root._matchIndex + 1) % root._matches.length
      }
      updateCurrentMark()
    }
    if (e.key === "Escape") {
      search.value = ""
      highlight("")
    }
  }

  btnNext.onclick = () => {
    if (root._matches.length === 0) return
    root._matchIndex = (root._matchIndex + 1) % root._matches.length
    updateCurrentMark()
  }

  btnPrev.onclick = () => {
    if (root._matches.length === 0) return
    root._matchIndex = (root._matchIndex - 1 + root._matches.length) % root._matches.length
    updateCurrentMark()
  }

  btnClear.onclick = () => {
    search.value = ""
    highlight("")
    search.focus()
  }
}
"""

_COMPONENT = st.components.v2.component(
    "searchable_text_viewer",
    html=_HTML,
    css=_CSS,
    js=_JS,
)


def searchable_text(text: str, *, height: int = 420, key: str) -> None:
    """Render a read-only searchable text viewer.

    Parameters
    ----------
    text:   The plain-text content to display.
    height: Height of the viewer in pixels (default 420).
    key:    Unique widget key (must be unique per page).
    """
    _COMPONENT(
        key=key,
        data={"text": text, "height": height},
        height=height + 46,  # +46 px for the toolbar
    )
```

## Usage in `pages/config.py`

```python
from src.searchable_text import searchable_text

# Inside an expander, as the "View & Search" tab content:
searchable_text(current_dd, height=460, key="dd_viewer")
searchable_text(current_bg, height=460, key="bg_viewer")
```

## Notes
- `st.components.v2.component()` (CCv2 inline API) requires Streamlit ≥ 1.40.
- The component is registered once at module import time (`_COMPONENT = st.components.v2.component(...)`). Multiple `searchable_text()` calls reuse the same registration with different `key` and `data`.
- The `height` passed to `_COMPONENT()` is `height + 46` to account for the toolbar — this sets the iframe height.
- The component passes `data` as a JSON object to the JS `component` parameter. The JS reads `data.text` and `data.height`.
- State (`_matchIndex`, `_matches`) is stored on the `root` DOM element so it survives Streamlit reruns without resetting.
