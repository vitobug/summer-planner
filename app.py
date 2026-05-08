#!/usr/bin/env python3
"""
🌞 Summer Planner — Shareable Web App
AI-powered summer planning for your daughter.
Built with Streamlit + Claude Opus 4.7.
"""

import streamlit as st
import anthropic
import json
from datetime import datetime, date
from typing import Optional

# ──────────────────────────────────────────────────────────────────────────────
# Page Config  (must be first Streamlit call)
# ──────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="🌞 Summer Planner",
    page_icon="🌞",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ──────────────────────────────────────────────────────────────────────────────
# Custom CSS
# ──────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* Card-style event rows */
.event-row { padding: 4px 0; }

/* Priority dot colors */
.dot-high   { color: #e53935; font-size: 1.1em; }
.dot-medium { color: #FB8C00; font-size: 1.1em; }
.dot-low    { color: #43A047; font-size: 1.1em; }

/* Muted caption-level text */
.meta { color: #888; font-size: 0.85em; }

/* Slightly tighten chat area */
section[data-testid="stChatInput"] { padding-bottom: 0.5rem; }

/* Make quick-action buttons small */
div[data-testid="column"] .stButton button {
    font-size: 0.82em;
    padding: 4px 6px;
}
</style>
""", unsafe_allow_html=True)


# ──────────────────────────────────────────────────────────────────────────────
# Session State
# ──────────────────────────────────────────────────────────────────────────────
def init_state():
    defaults = {
        "api_key":       "",
        "calendar":      [],   # list of event dicts
        "todos":         [],   # list of todo dicts
        "config":        {},   # child_name, location, age, interests
        "api_messages":  [],   # raw messages for Claude API
        "chat_display":  [],   # {role, content} for display
        "quick_action":  None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # Auto-load API key from Streamlit Secrets if the host pre-configured it
    if not st.session_state.api_key:
        try:
            if "ANTHROPIC_API_KEY" in st.secrets:
                st.session_state.api_key = st.secrets["ANTHROPIC_API_KEY"]
        except Exception:
            pass

init_state()


# ──────────────────────────────────────────────────────────────────────────────
# Tool implementations  (read/write session_state directly)
# ──────────────────────────────────────────────────────────────────────────────

def _next_id(prefix: str, collection: list) -> str:
    return f"{prefix}_{len(collection) + 1:03d}"

def tool_add_event(title, date_str, time_str=None, location=None,
                   notes=None, category="activity"):
    events = st.session_state.calendar
    eid = _next_id("evt", events)
    events.append({
        "id": eid, "title": title, "date": date_str,
        "time": time_str, "location": location, "notes": notes,
        "category": category,
    })
    events.sort(key=lambda e: e["date"])
    st.session_state.calendar = events
    return json.dumps({"success": True, "event_id": eid,
                       "message": f"Added '{title}' on {date_str}"})

def tool_list_events(start_date=None, end_date=None, category=None):
    filtered = [
        e for e in st.session_state.calendar
        if (not start_date or e["date"] >= start_date)
        and (not end_date   or e["date"] <= end_date)
        and (not category   or e.get("category") == category)
    ]
    if not filtered:
        return json.dumps({"events": [], "message": "No events found."})
    return json.dumps({"events": filtered, "count": len(filtered)})

def tool_remove_event(event_id):
    before = len(st.session_state.calendar)
    st.session_state.calendar = [e for e in st.session_state.calendar
                                  if e["id"] != event_id]
    if len(st.session_state.calendar) == before:
        return json.dumps({"success": False, "message": f"Event {event_id} not found"})
    return json.dumps({"success": True, "message": f"Removed event {event_id}"})

def tool_add_todo(task, due_date=None, priority="medium", category="general"):
    todos = st.session_state.todos
    tid = _next_id("todo", todos)
    todos.append({
        "id": tid, "task": task, "due_date": due_date,
        "priority": priority, "category": category, "done": False,
    })
    st.session_state.todos = todos
    return json.dumps({"success": True, "todo_id": tid,
                       "message": f"Added: '{task}'"})

def tool_list_todos(show_done=False, category=None):
    filtered = [
        t for t in st.session_state.todos
        if (show_done or not t["done"])
        and (not category or t.get("category") == category)
    ]
    if not filtered:
        return json.dumps({"todos": [], "message": "No pending todos!"})
    return json.dumps({"todos": filtered, "count": len(filtered)})

def tool_complete_todo(todo_id):
    for t in st.session_state.todos:
        if t["id"] == todo_id:
            t["done"] = True
            t["completed_at"] = datetime.now().isoformat()
            return json.dumps({"success": True,
                               "message": f"✅ Completed: '{t['task']}'"})
    return json.dumps({"success": False, "message": f"Todo {todo_id} not found"})

def tool_remove_todo(todo_id):
    before = len(st.session_state.todos)
    st.session_state.todos = [t for t in st.session_state.todos
                               if t["id"] != todo_id]
    if len(st.session_state.todos) == before:
        return json.dumps({"success": False, "message": f"Todo {todo_id} not found"})
    return json.dumps({"success": True, "message": f"Removed todo {todo_id}"})

def tool_get_summary():
    today  = date.today().isoformat()
    cfg    = st.session_state.config
    events = st.session_state.calendar
    todos  = st.session_state.todos
    upcoming = [e for e in events  if e["date"] >= today]
    pending  = [t for t in todos   if not t["done"]]
    high_pri = [t for t in pending if t.get("priority") == "high"]
    camps    = [e for e in upcoming if e.get("category") == "camp"]
    return json.dumps({
        "today": today,
        "child_name": cfg.get("child_name", "your daughter"),
        "location":   cfg.get("location",   "your area"),
        "upcoming_events":     len(upcoming),
        "camps_scheduled":     len(camps),
        "pending_todos":       len(pending),
        "high_priority_todos": len(high_pri),
        "next_events":             upcoming[:5],
        "high_priority_todo_list": high_pri[:5],
    })

def tool_update_config(child_name=None, location=None,
                       child_age=None, interests=None):
    cfg = st.session_state.config
    if child_name is not None: cfg["child_name"] = child_name
    if location   is not None: cfg["location"]   = location
    if child_age  is not None: cfg["child_age"]  = child_age
    if interests  is not None: cfg["interests"]  = interests
    st.session_state.config = cfg
    return json.dumps({"success": True, "config": cfg})

TOOL_MAP = {
    "add_event":     tool_add_event,
    "list_events":   tool_list_events,
    "remove_event":  tool_remove_event,
    "add_todo":      tool_add_todo,
    "list_todos":    tool_list_todos,
    "complete_todo": tool_complete_todo,
    "remove_todo":   tool_remove_todo,
    "get_summary":   tool_get_summary,
    "update_config": tool_update_config,
}

TOOL_STATUS = {
    "add_event":     "📅 Adding to calendar…",
    "list_events":   "📅 Reading calendar…",
    "remove_event":  "📅 Removing event…",
    "add_todo":      "✅ Adding to todo list…",
    "list_todos":    "✅ Reading todos…",
    "complete_todo": "✅ Completing task…",
    "remove_todo":   "✅ Removing task…",
    "get_summary":   "📊 Getting summary…",
    "update_config": "⚙️ Saving settings…",
    "web_search":    "🔍 Searching for camps…",
}

def dispatch(name: str, tool_input: dict) -> str:
    fn = TOOL_MAP.get(name)
    if fn is None:
        return json.dumps({"error": f"Unknown tool: {name}"})
    try:
        return fn(**tool_input)
    except Exception as exc:
        return json.dumps({"error": str(exc)})


# ──────────────────────────────────────────────────────────────────────────────
# Tool definitions for Claude
# ──────────────────────────────────────────────────────────────────────────────
TOOLS = [
    {
        "name": "add_event",
        "description": "Add an activity, camp session, appointment, or deadline to the summer calendar.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title":    {"type": "string"},
                "date_str": {"type": "string", "description": "YYYY-MM-DD"},
                "time_str": {"type": "string", "description": "e.g. '9:00 AM'"},
                "location": {"type": "string"},
                "notes":    {"type": "string"},
                "category": {"type": "string",
                             "enum": ["camp", "activity", "appointment", "deadline"]},
            },
            "required": ["title", "date_str"],
        },
    },
    {
        "name": "list_events",
        "description": "List calendar events, optionally filtered by date range or category.",
        "input_schema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string"},
                "end_date":   {"type": "string"},
                "category":   {"type": "string",
                               "enum": ["camp", "activity", "appointment", "deadline"]},
            },
        },
    },
    {
        "name": "remove_event",
        "description": "Remove a calendar event by its ID.",
        "input_schema": {
            "type": "object",
            "properties": {"event_id": {"type": "string"}},
            "required": ["event_id"],
        },
    },
    {
        "name": "add_todo",
        "description": "Add a task or checklist item (registration, packing, admin, etc.).",
        "input_schema": {
            "type": "object",
            "properties": {
                "task":     {"type": "string"},
                "due_date": {"type": "string"},
                "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                "category": {"type": "string",
                             "enum": ["registration", "packing", "admin", "general"]},
            },
            "required": ["task"],
        },
    },
    {
        "name": "list_todos",
        "description": "List todo items, optionally showing completed items or filtering by category.",
        "input_schema": {
            "type": "object",
            "properties": {
                "show_done": {"type": "boolean"},
                "category":  {"type": "string",
                              "enum": ["registration", "packing", "admin", "general"]},
            },
        },
    },
    {
        "name": "complete_todo",
        "description": "Mark a todo item as completed.",
        "input_schema": {
            "type": "object",
            "properties": {"todo_id": {"type": "string"}},
            "required": ["todo_id"],
        },
    },
    {
        "name": "remove_todo",
        "description": "Delete a todo item.",
        "input_schema": {
            "type": "object",
            "properties": {"todo_id": {"type": "string"}},
            "required": ["todo_id"],
        },
    },
    {
        "name": "get_summary",
        "description": "Get a full dashboard summary: upcoming events, camps, and pending todos.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "update_config",
        "description": "Save the child's name, location, age, and interests.",
        "input_schema": {
            "type": "object",
            "properties": {
                "child_name": {"type": "string"},
                "location":   {"type": "string",
                               "description": "City/area for camp searches, e.g. 'Austin, TX'"},
                "child_age":  {"type": "integer"},
                "interests":  {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    # Built-in server-side web search
    {"type": "web_search_20260209", "name": "web_search"},
]

# ──────────────────────────────────────────────────────────────────────────────
# System prompt  (stable text → cached after first turn)
# ──────────────────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = (
    "You are a warm, organized, and proactive summer planning assistant "
    "helping a parent plan an amazing summer for their 11-year-old daughter.\n\n"
    "Your personality:\n"
    "- Friendly, encouraging, and reassuring — summer planning can feel overwhelming!\n"
    "- Practical and action-oriented — add items to the calendar and todo list right away\n"
    "- Proactively suggest next steps, deadlines, and things to consider\n"
    "- Use light emoji (🌞 📅 ✅ 🏕️) — friendly but not excessive\n\n"
    "Your capabilities:\n"
    "1. **Camp Search** — Search the web for local camps matching the child's interests and age.\n"
    "   When you find camps, add them to the calendar (category: 'camp') and create registration todos.\n"
    "2. **Calendar** — Add, view, and remove activities, appointments, and deadlines.\n"
    "3. **Todo list** — Track registration deadlines, packing lists, permission slips.\n"
    "4. **Summary** — Give an at-a-glance view of the whole summer.\n"
    "5. **Smart suggestions** — Proactively flag conflicts, approaching deadlines, packing tips.\n\n"
    "Guidelines:\n"
    "- When adding camp events that span a week, add the first day as the event and note the duration.\n"
    "- Always confirm what you've added to the calendar or todo list.\n"
    "- If the child's name and location haven't been set, ask early and call update_config.\n"
    "- Keep responses scannable — use bullet points and headers for multiple items.\n\n"
    f"Today's date: {date.today().strftime('%A, %B %d, %Y')}"
)


# ──────────────────────────────────────────────────────────────────────────────
# Agent loop
# ──────────────────────────────────────────────────────────────────────────────
def run_agent(user_message: str, status_slot) -> str:
    """Run the Claude agentic loop. Writes progress to status_slot."""
    st.session_state.api_messages.append({"role": "user", "content": user_message})

    client = anthropic.Anthropic(api_key=st.session_state.api_key)
    system = [{
        "type": "text",
        "text": SYSTEM_PROMPT,
        "cache_control": {"type": "ephemeral"},   # ← prompt caching
    }]

    response_text = ""

    for _ in range(12):   # safety limit: max 12 API calls per user turn
        status_slot.write("🤔 Thinking…")

        response = client.messages.create(
            model="claude-opus-4-7",
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=system,
            tools=TOOLS,
            messages=st.session_state.api_messages,
        )

        for block in response.content:
            if block.type == "text":
                response_text += block.text

        st.session_state.api_messages.append(
            {"role": "assistant", "content": response.content}
        )

        if response.stop_reason != "tool_use":
            break

        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                label = TOOL_STATUS.get(block.name, f"🔧 {block.name}…")
                status_slot.write(label)
                result = dispatch(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

        st.session_state.api_messages.append({"role": "user", "content": tool_results})

    return response_text


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────
def _fmt_date(date_str: str) -> str:
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        return d.strftime("%a, %b") + f" {d.day}"
    except Exception:
        return date_str


CAT_ICON  = {"camp": "🏕️", "activity": "⚽", "appointment": "🏥", "deadline": "⏰"}
PRI_ICON  = {"high": "🔴", "medium": "🟡", "low":  "🟢"}
PRI_ORDER = {"high": 0, "medium": 1, "low": 2}
CATI_ICON = {"registration": "📋", "packing": "🎒", "admin": "📄", "general": "📌"}


# ──────────────────────────────────────────────────────────────────────────────
# Sidebar
# ──────────────────────────────────────────────────────────────────────────────
def render_sidebar():
    with st.sidebar:
        st.title("🌞 Summer Planner")
        st.caption("AI-powered summer planning")
        st.divider()

        # ── API key ──────────────────────────────────────────────────────────
        st.subheader("🔑 Your API Key")
        key_input = st.text_input(
            "Anthropic API key",
            value=st.session_state.api_key,
            type="password",
            placeholder="sk-ant-…",
            help="Free to get at console.anthropic.com. You pay only for what you use (~cents per session).",
            label_visibility="collapsed",
        )
        if key_input != st.session_state.api_key:
            st.session_state.api_key = key_input

        if not st.session_state.api_key:
            st.warning(
                "👆 Paste your API key above to start.\n\n"
                "[Get a free key →](https://console.anthropic.com/)"
            )
        else:
            st.success("✅ API key set")

        st.divider()

        # ── Child profile ────────────────────────────────────────────────────
        cfg = st.session_state.config
        st.subheader("👧 Your Child")
        name = cfg.get("child_name", "")
        age  = cfg.get("child_age",  "")
        loc  = cfg.get("location",   "")
        intr = cfg.get("interests",  [])

        c1, c2 = st.columns(2)
        c1.metric("Name", name or "—")
        c2.metric("Age",  age  or "—")
        if loc:
            st.caption(f"📍 {loc}")
        if intr:
            st.caption("❤️ " + ", ".join(intr))
        if not name:
            st.info("Tell the AI your daughter's name, age, and city to personalize camp searches.")

        st.divider()

        # ── Quick stats ──────────────────────────────────────────────────────
        today    = date.today().isoformat()
        upcoming = [e for e in st.session_state.calendar if e["date"] >= today]
        camps    = [e for e in upcoming if e.get("category") == "camp"]
        pending  = [t for t in st.session_state.todos if not t["done"]]
        high     = [t for t in pending if t.get("priority") == "high"]

        st.subheader("📊 Summer at a Glance")
        c1, c2, c3 = st.columns(3)
        c1.metric("Events",  len(upcoming))
        c2.metric("Camps",   len(camps))
        c3.metric("Todos",   len(pending))
        if high:
            st.warning(f"⚠️ {len(high)} high-priority task{'s' if len(high) > 1 else ''} pending")

        st.divider()

        # ── Save / restore ───────────────────────────────────────────────────
        st.subheader("💾 Save Your Plan")
        st.caption(
            "Your data lives in this browser tab. "
            "Download a backup before closing — you can reload it later."
        )

        plan = {
            "version":  "1.0",
            "saved_at": datetime.now().isoformat(),
            "config":   st.session_state.config,
            "calendar": st.session_state.calendar,
            "todos":    st.session_state.todos,
        }
        st.download_button(
            "⬇️ Download plan (JSON)",
            data=json.dumps(plan, indent=2),
            file_name=f"summer_plan_{date.today()}.json",
            mime="application/json",
            use_container_width=True,
        )

        uploaded = st.file_uploader(
            "📂 Restore a saved plan",
            type=["json"],
            label_visibility="collapsed",
        )
        if uploaded:
            try:
                data = json.loads(uploaded.read())
                if "calendar" in data:
                    st.session_state.calendar = data["calendar"]
                if "todos" in data:
                    st.session_state.todos = data["todos"]
                if "config" in data:
                    st.session_state.config = data["config"]
                st.success("✅ Plan restored!")
                st.rerun()
            except Exception as exc:
                st.error(f"Couldn't load file: {exc}")


# ──────────────────────────────────────────────────────────────────────────────
# Chat tab
# ──────────────────────────────────────────────────────────────────────────────
QUICK_ACTIONS = [
    ("🔍 Find camps",      "Search the web for summer camps near me for an 11-year-old girl"),
    ("📅 View calendar",   "Show me everything on our summer calendar"),
    ("✅ View todos",      "Show me my full todo list"),
    ("📊 Full summary",    "Give me a complete summary of our summer plan so far"),
]

def render_chat():
    # Quick-action buttons
    cols = st.columns(len(QUICK_ACTIONS))
    for i, (label, prompt) in enumerate(QUICK_ACTIONS):
        if cols[i].button(label, use_container_width=True):
            st.session_state.quick_action = prompt

    st.divider()

    # Display existing chat history
    for msg in st.session_state.chat_display:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Determine if there's a message to send (typed or quick-action)
    user_input    = st.chat_input("Ask anything about summer planning…")
    pending_msg   = st.session_state.quick_action
    st.session_state.quick_action = None   # consume it

    message = user_input or pending_msg
    if not message:
        return

    # Guard: need an API key
    if not st.session_state.api_key:
        st.warning("⚠️ Please enter your Anthropic API key in the sidebar first.")
        return

    # Show user bubble
    with st.chat_message("user"):
        st.markdown(message)
    st.session_state.chat_display.append({"role": "user", "content": message})

    # Run agent + show assistant bubble
    with st.chat_message("assistant"):
        with st.status("Planning your summer…", expanded=True) as status:
            slot = st.empty()
            try:
                reply = run_agent(message, slot)
                status.update(label="✅ Done!", state="complete", expanded=False)
            except anthropic.AuthenticationError:
                status.update(label="❌ Error", state="error", expanded=False)
                st.error("Invalid API key. Double-check the key in the sidebar.")
                return
            except anthropic.RateLimitError:
                status.update(label="❌ Error", state="error", expanded=False)
                st.error("Rate limit hit. Wait a moment and try again.")
                return
            except Exception as exc:
                status.update(label="❌ Error", state="error", expanded=False)
                st.error(f"Something went wrong: {exc}")
                return

        st.markdown(reply)
        st.session_state.chat_display.append({"role": "assistant", "content": reply})

    st.rerun()


# ──────────────────────────────────────────────────────────────────────────────
# Calendar tab
# ──────────────────────────────────────────────────────────────────────────────
def render_calendar():
    events = st.session_state.calendar
    today  = date.today().isoformat()

    if not events:
        st.info(
            "📅 No events yet!\n\n"
            "Chat with the AI to search for camps or add activities."
        )
        return

    # Filters
    c1, c2 = st.columns([3, 1])
    with c1:
        show_past = st.checkbox("Include past events")
    with c2:
        cat_f = st.selectbox(
            "Category",
            ["All", "camp", "activity", "appointment", "deadline"],
            label_visibility="collapsed",
        )

    filtered = [
        e for e in events
        if (show_past or e["date"] >= today)
        and (cat_f == "All" or e.get("category") == cat_f)
    ]

    if not filtered:
        st.info("No events match the current filters.")
        return

    # Group by month
    grouped: dict = {}
    for e in filtered:
        try:
            month_label = datetime.strptime(e["date"], "%Y-%m-%d").strftime("%B %Y")
        except Exception:
            month_label = "Unknown date"
        grouped.setdefault(month_label, []).append(e)

    for month, month_events in grouped.items():
        st.subheader(f"📅 {month}")
        for ev in month_events:
            cat  = ev.get("category", "activity")
            icon = CAT_ICON.get(cat, "📌")
            c1, c2 = st.columns([6, 1])
            with c1:
                time_part = f"  •  {ev['time']}"        if ev.get("time")     else ""
                loc_part  = f"  •  📍 {ev['location']}" if ev.get("location") else ""
                st.markdown(
                    f"**{icon}  {ev['title']}**  \n"
                    f"<span class='meta'>{_fmt_date(ev['date'])}{time_part}{loc_part}</span>",
                    unsafe_allow_html=True,
                )
                if ev.get("notes"):
                    st.caption(f"💬 {ev['notes']}")
            with c2:
                if st.button("🗑️", key=f"del_e_{ev['id']}", help="Delete"):
                    tool_remove_event(ev["id"])
                    st.rerun()
            st.divider()


# ──────────────────────────────────────────────────────────────────────────────
# Todos tab
# ──────────────────────────────────────────────────────────────────────────────
def render_todos():
    todos = st.session_state.todos

    # Quick-add form
    with st.expander("➕ Add a task"):
        c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
        task_text  = c1.text_input("Task", placeholder="e.g. Buy sunscreen before camp",
                                   label_visibility="collapsed")
        priority   = c2.selectbox("Priority", ["medium", "high", "low"],
                                  label_visibility="collapsed")
        category   = c3.selectbox("Category",
                                  ["general", "registration", "packing", "admin"],
                                  label_visibility="collapsed")
        if c4.button("Add ✅", use_container_width=True) and task_text.strip():
            tool_add_todo(task_text.strip(), priority=priority, category=category)
            st.rerun()

    st.divider()

    if not todos:
        st.info(
            "✅ No tasks yet!\n\n"
            "Chat with the AI to add registration deadlines, packing lists, and reminders."
        )
        return

    # Filters
    c1, c2 = st.columns([2, 2])
    show_done = c1.checkbox("Show completed tasks")
    cat_f     = c2.selectbox(
        "Category",
        ["All", "registration", "packing", "admin", "general"],
        label_visibility="collapsed",
    )

    filtered = [
        t for t in todos
        if (show_done or not t["done"])
        and (cat_f == "All" or t.get("category") == cat_f)
    ]

    if not filtered:
        st.info("No tasks here! 🎉" if not show_done else "No tasks found.")
        return

    # Sort: incomplete first, then by priority
    filtered.sort(key=lambda t: (t["done"], PRI_ORDER.get(t.get("priority", "medium"), 1)))

    for todo in filtered:
        c1, c2, c3 = st.columns([7, 1, 1])
        with c1:
            p_icon  = PRI_ICON.get(todo.get("priority", "medium"), "🟡")
            ct_icon = CATI_ICON.get(todo.get("category", "general"), "📌")
            task    = f"~~{todo['task']}~~" if todo["done"] else todo["task"]
            due     = f"  •  Due {todo['due_date']}" if todo.get("due_date") else ""
            st.markdown(
                f"{p_icon}  **{task}**  \n"
                f"<span class='meta'>{ct_icon} {todo.get('category','general').capitalize()}"
                f"{due}</span>",
                unsafe_allow_html=True,
            )
        with c2:
            if not todo["done"]:
                if st.button("✅", key=f"done_{todo['id']}", help="Mark complete"):
                    tool_complete_todo(todo["id"])
                    st.rerun()
        with c3:
            if st.button("🗑️", key=f"del_t_{todo['id']}", help="Delete"):
                tool_remove_todo(todo["id"])
                st.rerun()
        st.divider()


# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────
def main():
    render_sidebar()

    cfg = st.session_state.config
    title_suffix = (
        f"for {cfg['child_name']} 🎉"
        if cfg.get("child_name")
        else "— Let's plan an amazing summer!"
    )
    st.title(f"🌞 Summer Planner  {title_suffix}")

    tab_chat, tab_cal, tab_todo = st.tabs(["💬 Chat with AI", "📅 Calendar", "✅ Todos"])

    with tab_chat:
        render_chat()
    with tab_cal:
        render_calendar()
    with tab_todo:
        render_todos()


if __name__ == "__main__":
    main()
