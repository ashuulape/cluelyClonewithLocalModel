import tkinter as tk
import threading
import requests
import json
import os
import ctypes
from dotenv import load_dotenv
from tkinterweb import HtmlFrame
import webbrowser
import queue
import sample
import subprocess

# --- click-through support (Windows only) ---
text_queue = queue.Queue()
status_queue = queue.Queue()

# Launch gemini_web2api.py as a separate background process
gemini_process = subprocess.Popen(["python3", "gemini_web2api.py"])

try:
    import win32gui
    import win32con
    import win32api
    CLICK_THROUGH_AVAILABLE = True
except ImportError:
    CLICK_THROUGH_AVAILABLE = False

# --- global hotkey support (works even when the window has no focus,
#     which matters once click-through is on and can't be clicked) ---
try:
    import keyboard
    GLOBAL_HOTKEY_AVAILABLE = True
except ImportError:
    GLOBAL_HOTKEY_AVAILABLE = False

load_dotenv()


def _get_hwnd(tk_root):
    """Resolve the actual top-level window handle (not the child drawing area)."""
    tk_root.update_idletasks()
    hwnd = win32gui.GetParent(tk_root.winfo_id())
    if not hwnd:
        hwnd = tk_root.winfo_id()
    return hwnd


def make_click_through(tk_root):
    """Make the window transparent to mouse clicks (Windows only)."""
    if not CLICK_THROUGH_AVAILABLE:
        print("pywin32 not installed — run: pip install pywin32")
        return
    try:
        hwnd = _get_hwnd(tk_root)
        styles = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        styles = styles | win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, styles)
        win32gui.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
            win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED
        )
    except Exception as e:
        print(f"[click-through error] {e}")


def make_clickable_again(tk_root):
    """Undo click-through so the window responds to mouse input again."""
    if not CLICK_THROUGH_AVAILABLE:
        return
    try:
        hwnd = _get_hwnd(tk_root)
        styles = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        styles = styles & ~win32con.WS_EX_TRANSPARENT
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, styles)
        win32gui.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
            win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED
        )
    except Exception as e:
        print(f"[click-through error] {e}")


# ---- CONFIG ----

API_URL = "http://localhost:8081/v1/chat/completions"

gemeni_api_key='ashuulape'
gemini_model='gemini-3.7-flash'

conversation = []

# ---- COLORS (strict black & white, no accent) ----
BLACK = "#0A0A0A"
DARK = "#161616"
LIGHT_GRAY = "#2A2A2A"
WHITE = "#F5F5F5"
MUTED = "#8A8A8A"
RED = "#FF0000"

FONT = ("Helvetica Neue", 12)
FONT_BOLD = ("Helvetica Neue", 12, "bold")


def ask_model(user_message):
    conversation.append({"role": "user", "content": user_message})
    headers = {
        "Authorization": f"Bearer {gemeni_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost",
        "X-Title": "My Chat App",
    }
    data = {
        "model": gemini_model,
        "messages": conversation,
        # "reasoning": {"enabled": True},
    }
    try:
        resp = requests.post(API_URL, headers=headers, data=json.dumps(data))
        resp.raise_for_status()
        result = resp.json()
        message = result["choices"][0]["message"]
        conversation.append({
            "role": "assistant",
            "content": message.get("content"),
            "reasoning_details": message.get("reasoning_details"),
        })
        return message.get("content", "[No content returned]")
    except Exception as e:
        return f"[Error: {e}]"


# ---- APP WINDOW ----
def on_text(text):
    text_queue.put(text)


def on_status(status):
    status_queue.put(status)


def poll_queue():
    try:
        while True:
            text = text_queue.get_nowait()
            entry.delete(0, tk.END)
            entry.insert(0, text)
    except queue.Empty:
        pass

    try:
        while True:
            status = status_queue.get_nowait()
            status_label.configure(text=status)
    except queue.Empty:
        pass

    root.after(100, poll_queue)


def start_listening():
    status_label.configure(text="Starting...")
    sample.start(on_text, on_status)


def stop_listening():
    sample.stop()
    status_label.configure(text="")


root = tk.Tk()
root.title("Chat")
root.configure(bg=BLACK)
root.minsize(400, 500)
root.attributes("-toolwindow", True)
root.attributes("-topmost", True)
root.overrideredirect(True)

root.update()

hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
styles = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, styles | WS_EX_LAYERED)
ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, 0, 255, 0x2)

try:
    WDA_EXCLUDEFROMCAPTURE = 0x11
    ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
except:
    pass

# --- Header ---
header = tk.Frame(root, bg=BLACK, height=40)
header.pack(fill="x")
header.pack_propagate(False)

tk.Label(header, text="CHAT", bg=BLACK, fg=WHITE,
         font=("Helvetica Neue", 14, "bold")).pack(side="left", padx=20)

status_dot = tk.Label(header, text="●", bg=BLACK, fg="#00FF00", font=("Helvetica", 10))
status_dot.pack(side="right", padx=(0, 6))
tk.Label(header, text="clickable", bg=BLACK, fg=MUTED, font=("Helvetica Neue", 10)).pack(side="right")

divider = tk.Frame(root, bg=LIGHT_GRAY, height=1)
divider.pack(fill="x")
btn_frame = tk.Frame(root, bg=BLACK)
btn_frame.pack(pady=5, fill="x")

btn_row = tk.Frame(btn_frame, bg=BLACK)
btn_row.pack()

tk.Button(btn_row, text="Start", width=12, command=start_listening).pack(side="left", padx=5)
tk.Button(btn_row, text="Stop", width=12, command=stop_listening).pack(side="left", padx=5)

status_label = tk.Label(btn_frame, text="", bg=BLACK, fg=MUTED, font=("Helvetica Neue", 9, "italic"))
status_label.pack(pady=(4, 0))

# --- Scrollable message area ---
canvas_frame = tk.Frame(root, bg=BLACK)
canvas_frame.pack(fill="both", expand=True)

canvas = tk.Canvas(canvas_frame, bg=BLACK, highlightthickness=0)
scrollbar = tk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview,
                          bg=BLACK, troughcolor=BLACK, activebackground=LIGHT_GRAY, width=0)
messages_frame = tk.Frame(canvas, bg=BLACK)

messages_frame.bind(
    "<Configure>",
    lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
)

canvas_window = canvas.create_window((0, 0), window=messages_frame, anchor="nw")
canvas.configure(yscrollcommand=scrollbar.set)

canvas.pack(side="left", fill="both", expand=True)
scrollbar.pack(side="right", fill="y")


def on_canvas_resize(event):
    canvas.itemconfig(canvas_window, width=event.width)


canvas.bind("<Configure>", on_canvas_resize)


def _on_mousewheel(event):
    canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


canvas.bind_all("<MouseWheel>", _on_mousewheel)


def add_bubble(sender, text):
    is_user = sender == "You"

    row = tk.Frame(messages_frame, bg=BLACK)
    row.pack(fill="x", pady=6, padx=16)

    bubble_bg = WHITE if is_user else DARK
    text_fg = BLACK if is_user else WHITE
    anchor_side = "e" if is_user else "w"

    container = tk.Frame(row, bg=BLACK)
    container.pack(anchor=anchor_side)

    label = tk.Label(
        container, text=text, bg=bubble_bg, fg=text_fg,
        font=FONT, wraplength=320, justify="left",
        padx=14, pady=10
    )
    label.pack(anchor=anchor_side)

    tag = tk.Label(container, text=sender.upper(), bg=BLACK, fg=MUTED,
                    font=("Helvetica Neue", 8, "bold"))
    tag.pack(anchor=anchor_side, pady=(3, 0))

    canvas.update_idletasks()
    canvas.yview_moveto(1.0)


def add_typing_indicator():
    row = tk.Frame(messages_frame, bg=BLACK, name="typing")
    row.pack(fill="x", pady=6, padx=16, anchor="w")
    lbl = tk.Label(row, text="AI is typing...", bg=BLACK, fg=MUTED,
                   font=("Helvetica Neue", 10, "italic"))
    lbl.pack(anchor="w")
    canvas.update_idletasks()
    canvas.yview_moveto(1.0)
    return row


# --- Input area ---
input_area = tk.Frame(root, bg=BLACK)
input_area.pack(fill="x", side="bottom")

divider2 = tk.Frame(root, bg=LIGHT_GRAY, height=1)
divider2.pack(fill="x", side="bottom")

input_inner = tk.Frame(input_area, bg=DARK)
input_inner.pack(fill="x", padx=16, pady=14)

entry = tk.Entry(
    input_inner, bg=DARK, fg=WHITE, insertbackground=WHITE,
    font=FONT, relief="flat", bd=0, cursor="arrow"
)
entry.pack(side="left", fill="x", expand=True, ipady=10, padx=(12, 0))


def on_send():
    user_text = entry.get().strip()
    if not user_text:
        return
    entry.delete(0, tk.END)
    add_bubble("You", user_text)
    typing_row = add_typing_indicator()

    def worker():
        reply = ask_model(user_text)

        def update():
            typing_row.destroy()
            add_bubble("AI", reply)

        root.after(0, update)

    threading.Thread(target=worker, daemon=True).start()


send_btn = tk.Label(
    input_inner, text="SEND", bg=WHITE, fg=BLACK,
    font=("Helvetica Neue", 10, "bold"), padx=18, pady=10, cursor="hand2"
)
send_btn.pack(side="right", padx=6, pady=4)
send_btn.bind("<Button-1>", lambda e: on_send())


def on_enter_hover(e):
    send_btn.configure(bg=MUTED)


def on_leave_hover(e):
    send_btn.configure(bg=WHITE)


send_btn.bind("<Enter>", on_enter_hover)
send_btn.bind("<Leave>", on_leave_hover)

entry.bind("<Return>", lambda event: on_send())
entry.focus_set()

poll_queue()

# --- Toggle click-through with the Home key ---
click_through_state = {"on": False}


def toggle_click_through(event=None):
    click_through_state["on"] = not click_through_state["on"]
    if click_through_state["on"]:
        make_click_through(root)
        status_dot.configure(fg=RED)
    else:
        make_clickable_again(root)
        status_dot.configure(fg="#00FF00")


if GLOBAL_HOTKEY_AVAILABLE:
    keyboard.add_hotkey("ctrl+f12", lambda: root.after(0, toggle_click_through))
else:
    print("keyboard module not installed — run: pip install keyboard")
    print("Falling back to a window-focused hotkey (won't work once click-through is on).")
    root.bind_all("<Control-F12>", toggle_click_through)


# --- Clean shutdown: kill the background gemini_web2api process too ---
def on_close():
    gemini_process.terminate()
    root.destroy()


root.protocol("WM_DELETE_WINDOW", on_close)

root.mainloop()