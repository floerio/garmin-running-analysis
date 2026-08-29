# F05 — Chat Mode with intent classification

## Status
Not implemented.

## Dependencies
- F01 (Multi-page navigation) — chat logic should live in `pages/chat.py`.
- F06 (Follow-up suggestions) — suggestions are generated only for `NEW_QUERY` intent; the two features are designed together.

## What this feature does

Currently every question always runs the full SQL pipeline (generate SQL → query → answer → chart). This feature adds an optional **Chat Mode** that classifies each question before deciding how to answer it.

When Chat Mode is **on**, each question is first classified by the LLM into one of four intents:

| Intent | Meaning | Action |
|---|---|---|
| `NEW_QUERY` | Needs fresh data from the database | Full SQL pipeline (same as today) |
| `FOLLOWUP` | Discussing/interpreting the current result | Conversational answer, no new SQL |
| `OUT_OF_SCOPE` | General knowledge question unrelated to data | Free-form answer, no SQL |
| `UNCLEAR` | Greeting, small talk, meta-question | Treated as `NEW_QUERY` (safe fallback) |

When Chat Mode is **off** (default), every question runs `NEW_QUERY` path — identical to current behaviour.

Visual indicators distinguish intent type in the conversation:
- `NEW_QUERY` — robot avatar (`:material/smart_toy:`)
- `FOLLOWUP` — chat avatar + `:violet-badge:` label
- `OUT_OF_SCOPE` — chat avatar + `:orange-badge:` label

---

## New files and changes required

### 1. Three new prompt files

**`prompts/chat_intent.md`**
```
# Role
You are an intent classifier for a data assistant app. Your only job is to decide whether the user's latest question requires a new database query or is a follow-up discussion about the current result.

# Context

## Conversation history
{history}

## Last query result (preview)
{last_result}

# Task

The user just asked: "{question}"

Decide which of the following applies:

- **NEW_QUERY** — the user is asking for data that is not in the current result (different time period, different metric, different filter, new topic entirely)
- **FOLLOWUP** — the user is asking about, reflecting on, or discussing the current result (e.g. "why is that?", "what could cause this?", "what does this mean?", "is that good or bad?")
- **OUT_OF_SCOPE** — the question has nothing to do with the data at all; it is a general knowledge question or a question about a concept not in the dataset (e.g. "what is VO2 max?", "how does heart rate drift work?")
- **UNCLEAR** — not a data question at all: greetings, small talk, meta-questions about the assistant. Do NOT use this for anything that could plausibly be answered by querying the data.

Rules:
- Questions about causes, reasons, explanations, interpretations, or recommendations based on visible data → **FOLLOWUP**
- Questions that reference a specific value, trend, or pattern already visible in the result → **FOLLOWUP**
- Questions that ask for different data, a different time range, a different grouping, or a new topic → **NEW_QUERY**
- Questions about concepts, training theory, or topics not in the dataset → **OUT_OF_SCOPE**
- Default to **NEW_QUERY** whenever there is any doubt
- Only classify as **FOLLOWUP** if the question clearly cannot be answered without the previous result

Return ONLY one of these four words: NEW_QUERY, FOLLOWUP, OUT_OF_SCOPE, or UNCLEAR
No explanation. No punctuation. Just the word.
```

**`prompts/chat_followup.md`**
```
# Role
You are a running coach and data analyst in a conversational session. You are discussing the results of a previous data query. Do not run new queries — work with the data already available.

# Context

## Conversation history
{history}

## The previous question was
"{last_question}"

## The current data result is
{last_result}

# Task

The user is now asking a follow-up question about this result:

"{question}"

Respond conversationally and directly. You may reference specific numbers or patterns from the result above. Focus on running performance, training patterns, and improvement — not generic advice.

Do not use a rigid structured format. Answer naturally, as an expert analyst would in a conversation. Be concise and specific.
```

**`prompts/chat_general.md`**
```
# Role
You are a helpful running coach and data analyst. You are in a free-form conversation. Answer the question directly and naturally — no database queries, no structured sections, no data tables.

# Context

## Conversation history
{history}

# Task

The user asks:

"{question}"

Answer conversationally and helpfully. You may draw on general running, training, or physiology knowledge. Be concise and specific.
```

### 2. New functions in `src/core.py`

Add `classify_intent()` and `generate_followup_suggestions()` to `src/core.py`:

```python
def classify_intent(prompt: str) -> str:
    """Classify user question as NEW_QUERY, FOLLOWUP, OUT_OF_SCOPE, or UNCLEAR.
    Falls back to NEW_QUERY on any unexpected response or error.
    """
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        result = response.choices[0].message.content.strip().upper()
        if result in ("NEW_QUERY", "FOLLOWUP", "UNCLEAR", "OUT_OF_SCOPE"):
            return result
        logger.warning("Unexpected intent classification response: %s — falling back to NEW_QUERY", result)
        return "NEW_QUERY"
    except Exception as e:
        logger.error("Intent classification failed: %s — falling back to NEW_QUERY", e)
        return "NEW_QUERY"
```

### 3. Register new prompts in `src/prompt_manager.py`

Add the three new prompt names to `PROMPT_NAMES` and `PROMPT_META`:

```python
PROMPT_NAMES = [
    "sql_guidelines",
    "generate_sql",
    "fix_sql",
    "generate_chart_code",
    "formulate_answer",
    "chat_intent",       # NEW
    "chat_followup",     # NEW
    "chat_general",      # NEW
]

# Add to PROMPT_META:
"chat_intent": {
    "title": "Chat Mode — Intent classifier",
    "description": (
        "Used in Chat Mode only. Classifies the user's question as NEW_QUERY, FOLLOWUP, "
        "OUT_OF_SCOPE, or UNCLEAR. Falls back to NEW_QUERY when unclear."
    ),
    "placeholders": [
        ("{question}",    "The user's latest question."),
        ("{last_result}", "A preview of the last query result."),
        ("{history}",     "The conversation history for context."),
    ],
},
"chat_followup": {
    "title": "Chat Mode — Follow-up answer",
    "description": (
        "Used in Chat Mode when intent is FOLLOWUP. Gives a conversational response "
        "based on the existing result — no new SQL query is run."
    ),
    "placeholders": [
        ("{question}",      "The user's follow-up question."),
        ("{last_question}", "The previous question that produced the current result."),
        ("{last_result}",   "The current query result as a formatted text table."),
        ("{history}",       "The full conversation history."),
    ],
},
"chat_general": {
    "title": "Chat Mode — General answer",
    "description": (
        "Used in Chat Mode when intent is OUT_OF_SCOPE. "
        "Answers freely without SQL or data context."
    ),
    "placeholders": [
        ("{question}", "The user's question."),
        ("{history}",  "The conversation history for context."),
    ],
},
```

Also update `prompt_manager.render()` — the current implementation only injects `{sql_guidelines}`. It needs to remain compatible with `{history}`, `{last_result}`, `{last_question}`, `{question}` which are passed as `**kwargs` and already handled by the generic loop. No change needed there.

### 4. Add Config page toggles

In `pages/config.py`, add two new sections:

**Chat Mode toggle:**
```python
st.subheader("Chat Mode")
st.caption(
    "When enabled, only the first question triggers a full database query. "
    "Follow-up questions (e.g. 'why is that?', 'explain that further') are answered "
    "conversationally based on the current result — without running new SQL. "
    "The app automatically detects whether a new question needs fresh data or is a follow-up. "
    "When in doubt, it always runs a new query (safe fallback). "
    "Turn this off to always run the full SQL pipeline for every question."
)
st.session_state.setdefault("chat_mode", False)
st.session_state.chat_mode = st.toggle(
    "Enable Chat Mode",
    value=st.session_state.chat_mode,
)
if st.session_state.chat_mode:
    st.info(":material/chat: Chat Mode is **on** — follow-up questions will be answered conversationally.")
else:
    st.info(":material/database: Chat Mode is **off** — every question runs the full SQL pipeline.")
```

### 5. Update `pages/chat.py` with intent-aware pipeline

Key changes to the question-handling block:

```python
if question:
    history = st.session_state.history
    chat_mode = st.session_state.get("chat_mode", False)

    with st.chat_message("user"):
        st.write(question)

    # ── Classify intent ───────────────────────────────────────────────────
    intent = "NEW_QUERY"
    if chat_mode and history:
        last_item = history[-1]
        last_result_str = core.format_result_for_prompt(last_item["df"])
        history_block = core.format_history_for_prompt(history)
        with st.spinner("Analysing question..."):
            intent_prompt = prompt_manager.render(
                "chat_intent",
                st.session_state["prompts"],
                question=question,
                last_result=last_result_str,
                history=history_block,
            )
            intent = core.classify_intent(intent_prompt)
        if intent == "UNCLEAR":
            intent = "NEW_QUERY"

    assistant_avatar = ":material/chat:" if intent in ("FOLLOWUP", "OUT_OF_SCOPE") else ":material/smart_toy:"

    with st.chat_message("assistant", avatar=assistant_avatar):

        if intent == "OUT_OF_SCOPE":
            history_block = core.format_history_for_prompt(history)
            with st.spinner("Thinking..."):
                general_prompt = prompt_manager.render(
                    "chat_general",
                    st.session_state["prompts"],
                    question=question,
                    history=history_block,
                )
                answer = core.formulate_answer(general_prompt)
            st.caption(":orange-badge[:material/chat: Chat Mode — general question]")
            st.write(answer)
            df = pd.DataFrame()
            final_sql = "-- general question (no query)"
            fig = None
            chart_on_demand = False

        elif intent == "FOLLOWUP":
            last_item = history[-1]
            last_result_str = core.format_result_for_prompt(last_item["df"])
            history_block = core.format_history_for_prompt(history)
            with st.spinner("Thinking..."):
                followup_prompt = prompt_manager.render(
                    "chat_followup",
                    st.session_state["prompts"],
                    question=question,
                    last_question=last_item["question"],
                    last_result=last_result_str,
                    history=history_block,
                )
                answer = core.formulate_answer(followup_prompt)
            st.caption(":violet-badge[:material/chat: Chat Mode — conversational follow-up]")
            st.write(answer)
            df = last_item["df"]
            final_sql = "-- follow-up (no new query)"
            fig = None
            chart_on_demand = False

        else:
            # NEW_QUERY — existing full pipeline (unchanged)
            ...

    # Store intent in history item
    st.session_state.history.append({
        "question":        question,
        "final_sql":       final_sql,
        "answer":          answer,
        "df":              df,
        "fig":             fig,
        "chart_on_demand": chart_on_demand,
        "intent":          intent,   # NEW field
    })
```

Also update the history rendering loop to show intent badges for past items:

```python
for i, item in enumerate(st.session_state.history):
    with st.chat_message("user"):
        st.write(item["question"])
    is_followup = item.get("intent") == "FOLLOWUP"
    is_oos = item.get("intent") == "OUT_OF_SCOPE"
    avatar = ":material/chat:" if (is_followup or is_oos) else ":material/smart_toy:"
    with st.chat_message("assistant", avatar=avatar):
        if is_followup:
            st.caption(":violet-badge[:material/chat: Chat Mode — conversational follow-up]")
        elif is_oos:
            st.caption(":orange-badge[:material/chat: Chat Mode — general question]")
        st.write(item["answer"])
        if not item["df"].empty and not is_oos:
            st.dataframe(item["df"], width="stretch")
        _render_chart_button(i)
        with st.expander(":material/code: SQL", expanded=False):
            st.code(item["final_sql"], language="sql")
```

Also add a sidebar indicator when Chat Mode is on:

```python
if st.session_state.get("chat_mode"):
    st.caption(":violet[:material/chat: Chat Mode on — follow-up questions are answered conversationally]")
```

### 6. `format_result_for_prompt()` in `src/core.py`

This feature requires `core.format_result_for_prompt(df)` (see F14). If F14 has not been implemented yet, use `df.to_string(index=False)` as a temporary substitute.

## Notes
- Chat Mode defaults to **off** — existing behaviour is fully preserved.
- Intent classification adds one extra LLM call per question when Chat Mode is on and there is prior history. If the first question has no history, classification is skipped and `NEW_QUERY` is used directly.
- The `formulate_answer()` function in `core.py` already accepts a plain prompt string — it can be reused for follow-up and general answers without modification.
