# F08 — Business Glossary

## Status
Not implemented.

## Dependencies
- F09 (Searchable text viewer) — the Business Glossary editor on the Config page uses the searchable viewer component.
- F10 (View/Edit tabs) — the Business Glossary uses the same View/Edit tab pattern as the Data Dictionary.

## What this feature does

A **Business Glossary** is a free-text Markdown file that defines domain-specific terms, informal phrases, and aliases that users might use when asking questions — and maps them to the actual data columns and metrics. The LLM receives this as context when generating SQL and formulating answers, allowing it to correctly interpret phrases like "long run", "easy run", "tempo", "race", "recovery run", etc.

The glossary is:
- Stored in `business_glossary/default.md` (never modified by the app)
- Editable at runtime via the Config page (user override saved to `business_glossary/user/default.md`, gitignored)
- Injected into prompts as `{business_glossary}` placeholder
- Shown with a searchable viewer + text area editor (same as data dictionary, see F09/F10)

---

## Step 1 — Create `business_glossary/default.md`

Create the file with running-specific content. Example structure:

```markdown
# Running Glossary

This glossary defines terms and aliases used in user questions so the AI correctly
maps informal language to the right columns and metrics.

---

## Long Run
**Refers to:** A training run with a distance significantly above average.
**Maps to:** Rows where `Distance` is in the top quartile, typically > 15 km.

## Easy Run / Recovery Run
**Refers to:** A low-intensity training run.
**Maps to:** Rows where `Avg HR` is below ~140 bpm or `Avg Pace` is slow (> 6:30 /km).

## Tempo Run / Threshold Run
**Refers to:** A sustained effort at lactate threshold pace.
**Maps to:** Rows where `Avg HR` is ~160–175 bpm or `Avg Pace` is fast (< 5:00 /km) for a sustained effort.

## Race / Competition
**Refers to:** A competitive running event.
**Maps to:** Activities where `Title` contains "Race", "HM", "Marathon", "5K", "10K", or similar.

## Interval / Speed Work
**Refers to:** A workout with repeated fast efforts.
**Maps to:** Activities where `Title` contains "Interval", "Speed", "Track", or similar.

## Hamburg / Home
**Refers to:** Runs done in Hamburg.
**Maps to:** Rows where `Title` contains "Hamburg" (infer from title, no location column).

## Weekly / Monthly Volume
**Refers to:** Total distance in a week or month.
**Maps to:** Aggregate `Distance` grouped by `strftime('%Y-%W', Date)` (weekly) or `strftime('%Y-%m', Date)` (monthly).

## Heart Rate Zones
**Refers to:** Training intensity zones based on heart rate.
**Notes:** No zone column exists in the data. Approximate using `Avg HR`: Zone 1 < 130, Zone 2 130–145, Zone 3 145–160, Zone 4 160–175, Zone 5 > 175 bpm.
```

This content is a starting point — the user can edit it via the Config page at runtime.

---

## Step 2 — Create `src/business_glossary_manager.py`

```python
"""Business glossary manager for the AI Data Assistant.

Originals live in business_glossary/ and are never modified by the app.
User overrides are written to business_glossary/user/ (gitignored).

Public API
----------
load()              → str    Load the active business glossary text
save_user(text)              Save a user override
revert()                     Delete the user override, revert to default
is_modified()       → bool   True if a user override exists
original_text()     → str    Always returns the original (unmodified) text
"""

import os
import re

GLOSSARY_DIR = "business_glossary"
DEFAULT_FILE = os.path.join(GLOSSARY_DIR, "default.md")
USER_FILE = os.path.join(GLOSSARY_DIR, "user", "default.md")


def _strip_comment(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def is_modified() -> bool:
    return os.path.exists(USER_FILE)


def original_text() -> str:
    return _strip_comment(_read(DEFAULT_FILE))


def load() -> str:
    path = USER_FILE if is_modified() else DEFAULT_FILE
    return _strip_comment(_read(path))


def save_user(text: str) -> None:
    os.makedirs(os.path.dirname(USER_FILE), exist_ok=True)
    with open(USER_FILE, "w", encoding="utf-8") as f:
        f.write(text)


def revert() -> None:
    if os.path.exists(USER_FILE):
        os.remove(USER_FILE)
```

---

## Step 3 — Add `{business_glossary}` to prompts

Update the following prompt files to include `{business_glossary}` where the LLM benefits from domain knowledge:

**`prompts/generate_sql.md`** — add a section:
```
## Business glossary
{business_glossary}
```

**`prompts/formulate_answer.md`** — add a section:
```
## Business glossary
{business_glossary}
```

**`prompts/suggest_followups.md`** (F06) — add a section if implemented.

**`prompts/chat_followup.md`** (F05) — add a section if implemented.

---

## Step 4 — Update `src/prompt_manager.py`

In `render()`, inject `{business_glossary}` from the prompts dict:

```python
def render(name: str, prompts: dict[str, str], **kwargs) -> str:
    text = prompts.get(name) or get(name)
    text = text.replace("{sql_guidelines}", prompts.get("sql_guidelines", ""))
    text = text.replace("{data_dictionary}", prompts.get("data_dictionary", ""))
    text = text.replace("{business_glossary}", prompts.get("business_glossary", ""))  # ADD THIS
    for key, value in kwargs.items():
        text = text.replace(f"{{{key}}}", value if value is not None else "")
    return text
```

Also update `PROMPT_META` for `generate_sql` and `formulate_answer` to list `{business_glossary}` as an available placeholder.

---

## Step 5 — Update `app.py` startup (after F01)

Load the business glossary at startup and inject into prompts:

```python
from src import business_glossary_manager

if "prompts" not in st.session_state:
    prompts = prompt_manager.load_all()
    prompts["data_dictionary"] = data_dictionary_manager.load()
    prompts["business_glossary"] = business_glossary_manager.load()  # ADD THIS
    st.session_state["prompts"] = prompts

if "business_glossary" not in st.session_state:
    st.session_state["business_glossary"] = business_glossary_manager.load()
```

---

## Step 6 — Add Business Glossary editor to `pages/config.py`

```python
from src import business_glossary_manager
from src.searchable_text import searchable_text   # requires F09

st.subheader("Business Glossary")
st.caption(
    "Defines running terms and aliases so the LLM correctly interprets "
    "ambiguous questions (e.g. 'easy run', 'tempo', 'long run', 'race'). "
    "Changes take effect immediately and are saved to `business_glossary/user/`. "
    "The original file is never modified. Revert restores the original at any time."
)

bg_modified = business_glossary_manager.is_modified()
bg_badge = ":material/edit: **Modified**" if bg_modified else ":material/check_circle: Original"

with st.expander(f"**Business glossary** — {bg_badge}", expanded=False):
    current_bg = st.session_state.get("business_glossary", business_glossary_manager.load())

    tab_view, tab_edit = st.tabs([":material/search: View & Search", ":material/edit: Edit"])

    with tab_view:
        searchable_text(current_bg, height=460, key="bg_viewer")

    with tab_edit:
        edited_bg = st.text_area(
            "Business glossary text",
            value=current_bg,
            height=460,
            key="bg_editor",
            label_visibility="collapsed",
        )

        col_save, col_revert, _ = st.columns([1, 1, 4])

        with col_save:
            if st.button(":material/save: Save", key="save_bg", width="stretch"):
                business_glossary_manager.save_user(edited_bg)
                st.session_state["business_glossary"] = edited_bg
                st.session_state["prompts"]["business_glossary"] = edited_bg
                st.success("Saved.")
                st.rerun()

        with col_revert:
            if bg_modified:
                if st.button(
                    ":material/restart_alt: Revert to original",
                    key="revert_bg",
                    width="stretch",
                ):
                    business_glossary_manager.revert()
                    reverted = business_glossary_manager.load()
                    st.session_state["business_glossary"] = reverted
                    st.session_state["prompts"]["business_glossary"] = reverted
                    st.success("Reverted to original.")
                    st.rerun()
```

---

## Step 7 — Add `business_glossary/user/` to `.gitignore`

```
business_glossary/user/
```

## Notes
- The glossary content is project-specific. The example above is a starting point for running data — the user customises it at runtime.
- If F09 (searchable text viewer) is not implemented yet, replace the `tab_view` content with a plain `st.text_area(..., disabled=True)` as a fallback.
- If F10 (tabs) is not implemented yet, show only the edit text area without tabs.
