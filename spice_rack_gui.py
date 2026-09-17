import tkinter as tk
from tkinter import ttk, messagebox
import time

# --- Touchscreen Color Palette & Fonts ---
BG_COLOR = "#121212"
CARD_COLOR = "#1E1E1E"
ACCENT_COLOR = "#FF6F00"      # Warm spice orange
ACCENT_MUTED = "#E65100"
TEXT_COLOR = "#FFFFFF"
TEXT_MUTED = "#B0BEC5"
ALERT_COLOR = "#D32F2F"
SUCCESS_COLOR = "#388E3C"

FONT_HEADER = ("Helvetica", 16, "bold")
FONT_SUBHEADER = ("Helvetica", 13, "bold")
FONT_BODY = ("Helvetica", 11)
FONT_BTN = ("Helvetica", 11, "bold")
FONT_LARGE_NUM = ("Helvetica", 28, "bold")

class VirtualKeyboard(tk.Toplevel):
    """Touchscreen QWERTY on-screen keyboard popup."""
    def __init__(self, parent, target_var, title="Enter Text"):
        super().__init__(parent)
        self.target_var = target_var
        self.title(title)
        self.geometry("780x260+10+210")
        self.configure(bg=CARD_COLOR)
        self.transient(parent)
        self.grab_set()

        keys = [
            ['1','2','3','4','5','6','7','8','9','0','Back'],
            ['Q','W','E','R','T','Y','U','I','O','P'],
            ['A','S','D','F','G','H','J','K','L'],
            ['Z','X','C','V','B','N','M','Space','Done']
        ]

        for r_idx, row in enumerate(keys):
            f = tk.Frame(self, bg=CARD_COLOR)
            f.pack(expand=True, fill="both", padx=5, pady=2)
            for k in row:
                btn_width = 8 if k in ['Back', 'Space', 'Done'] else 4
                cmd = lambda val=k: self.press(val)
                tk.Button(f, text=k, font=("Helvetica", 12, "bold"), bg="#333", fg="white",
                          activebackground=ACCENT_COLOR, relief="flat", width=btn_width,
                          command=cmd).pack(side="left", expand=True, fill="both", padx=2)

    def press(self, key):
        cur = self.target_var.get()
        if key == 'Back':
            self.target_var.set(cur[:-1])
        elif key == 'Space':
            self.target_var.set(cur + " ")
        elif key == 'Done':
            self.destroy()
        else:
            self.target_var.set(cur + key)


class SpiceApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Automated Spice Rack")
        self.geometry("800x480")
        self.configure(bg=BG_COLOR)
        self.resizable(False, False)

        # Spice canister capacities (grams)
        self.max_capacity = 100.0
        self.spices = {
            1: {"name": "Paprika", "current": 85.0},
            2: {"name": "Cumin", "current": 12.0},  # Trigger low alert
            3: {"name": "Garlic Powder", "current": 60.0},
            4: {"name": "Black Pepper", "current": 45.0},
            5: {"name": "Oregano", "current": 8.0},  # Low alert
            6: {"name": "Chili Flakes", "current": 70.0},
            7: {"name": "Coriander", "current": 55.0},
        }

        # Preset spice blends
        self.seasonings = {
            "Taco Seasoning": {1: 0.4, 2: 0.3, 3: 0.2, 4: 0.1},
            "Italian Blend": {5: 0.6, 3: 0.4},
            "Curry Base": {2: 0.5, 7: 0.5},
            "Steak Rub": {4: 0.6, 3: 0.4}
        }

        # Navigation & Dispense state
        self.selected_item = None
        self.selected_is_seasoning = False
        self.target_slot_to_replace = None
        self.active_dispense_targets = {}

        # Main dynamic container
        self.container = tk.Frame(self, bg=BG_COLOR)
        self.container.pack(fill="both", expand=True)

        self.frames = {}
        for F in (HomeView, IndividualSpicesView, ReplaceSpiceSelectView,
                  ReplaceSpiceInputView, SeasoningsView, SeasoningSelectSpicesView,
                  SeasoningRatiosView, DispensePrepView, DispensingProgressView,
                  CapacityView, SettingsView):
            page_name = F.__name__
            frame = F(parent=self.container, controller=self)
            self.frames[page_name] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)

        self.show_frame("HomeView")

    def show_frame(self, page_name):
        frame = self.frames[page_name]
        if hasattr(frame, "on_show"):
            frame.on_show()
        frame.tkraise()

    def get_low_spices(self):
        return [f"{s['name']} (Slot {i})" for i, s in self.spices.items() if (s['current'] / self.max_capacity) < 0.2]

    def tare_scales(self):
        """Simulate scale tare by resetting all canisters to full capacity (100.0 g)."""
        for s in self.spices.values():
            s["current"] = self.max_capacity


# --- UI Helper Components ---
def create_nav_btn(parent, text, command, bg="#2A2A2A", fg="white", width=12, height=2):
    return tk.Button(parent, text=text, font=FONT_BTN, bg=bg, fg=fg,
                     activebackground=ACCENT_COLOR, relief="flat",
                     command=command, width=width, height=height, bd=0)


# --- 1. Home View ---
class HomeView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller

        side = tk.Frame(self, bg=CARD_COLOR, width=170)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)

        tk.Label(side, text="MENU", font=FONT_HEADER, bg=CARD_COLOR, fg=ACCENT_COLOR).pack(pady=10)
        create_nav_btn(side, "Spices", lambda: controller.show_frame("IndividualSpicesView")).pack(fill="x", pady=4, padx=5)
        create_nav_btn(side, "Seasonings", lambda: controller.show_frame("SeasoningsView")).pack(fill="x", pady=4, padx=5)
        create_nav_btn(side, "Capacity", lambda: controller.show_frame("CapacityView")).pack(fill="x", pady=4, padx=5)
        create_nav_btn(side, "Settings", lambda: controller.show_frame("SettingsView")).pack(fill="x", pady=4, padx=5)

        dash = tk.Frame(self, bg=BG_COLOR)
        dash.pack(side="right", fill="both", expand=True, padx=10, pady=10)

        tk.Label(dash, text="Spice Rack Station", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w")

        self.alert_card = tk.LabelFrame(dash, text=" Alerts & Notifications ", font=FONT_SUBHEADER,
                                        bg=CARD_COLOR, fg=ALERT_COLOR, padx=10, pady=10)
        self.alert_card.pack(fill="x", pady=12)

        self.alert_label = tk.Label(self.alert_card, text="", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR, justify="left")
        self.alert_label.pack(anchor="w")

        status_box = tk.LabelFrame(dash, text=" System Status ", font=FONT_SUBHEADER,
                                   bg=CARD_COLOR, fg=ACCENT_COLOR, padx=10, pady=10)
        status_box.pack(fill="both", expand=True)

        tk.Label(status_box, text="7 Canisters Loaded\nDispenser Ready (Sequential Mode)\nHardware Status: OK",
                 font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_MUTED, justify="left").pack(anchor="w")

    def on_show(self):
        lows = self.controller.get_low_spices()
        if lows:
            self.alert_label.config(text=f"Low spice quantity detected:\n- " + "\n- ".join(lows), fg="#FF8A80")
        else:
            self.alert_label.config(text="All spice canisters adequately filled.", fg=SUCCESS_COLOR)


# --- 2. Individual Spices View ---
class IndividualSpicesView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)

        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=6, padx=5)
        create_nav_btn(side, "Change Spice", lambda: controller.show_frame("ReplaceSpiceSelectView")).pack(fill="x", pady=6, padx=5)

        self.grid_frame = tk.Frame(self, bg=BG_COLOR)
        self.grid_frame.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    def on_show(self):
        for widget in self.grid_frame.winfo_children():
            widget.destroy()

        tk.Label(self.grid_frame, text="Select Spice to Dispense", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w", pady=5)
        cards = tk.Frame(self.grid_frame, bg=BG_COLOR)
        cards.pack(fill="both", expand=True)

        for slot_id, data in self.controller.spices.items():
            r = 0 if slot_id <= 4 else 1
            c = (slot_id - 1) % 4
            btn = tk.Button(cards, text=f"{data['name']}\n\n{data['current']:.1f}g left",
                            font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, relief="ridge", bd=2,
                            activebackground=ACCENT_COLOR,
                            command=lambda sid=slot_id: self.select_spice(sid))
            btn.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
            cards.grid_columnconfigure(c, weight=1)
            cards.grid_rowconfigure(r, weight=1)

    def select_spice(self, slot_id):
        self.controller.selected_item = slot_id
        self.controller.selected_is_seasoning = False
        self.controller.show_frame("DispensePrepView")


# --- 3. Change Spice Workflow ---
class ReplaceSpiceSelectView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Back", lambda: controller.show_frame("IndividualSpicesView")).pack(fill="x", pady=6, padx=5)

        self.content = tk.Frame(self, bg=BG_COLOR)
        self.content.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    def on_show(self):
        for w in self.content.winfo_children():
            w.destroy()

        tk.Label(self.content, text="Select Spice Canister to Replace", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w", pady=5)
        cards = tk.Frame(self.content, bg=BG_COLOR)
        cards.pack(fill="both", expand=True)

        for slot_id, data in self.controller.spices.items():
            r = 0 if slot_id <= 4 else 1
            c = (slot_id - 1) % 4
            btn = tk.Button(cards, text=f"Slot {slot_id}\n\n{data['name']}",
                            font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, relief="ridge",
                            command=lambda s=slot_id: self.target_selected(s))
            btn.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
            cards.grid_columnconfigure(c, weight=1)
            cards.grid_rowconfigure(r, weight=1)

    def target_selected(self, slot_id):
        self.controller.target_slot_to_replace = slot_id
        self.controller.show_frame("ReplaceSpiceInputView")


class ReplaceSpiceInputView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.new_name_var = tk.StringVar()

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Cancel", lambda: controller.show_frame("IndividualSpicesView")).pack(fill="x", pady=6, padx=5)

        center = tk.Frame(self, bg=BG_COLOR)
        center.pack(side="right", fill="both", expand=True, padx=20, pady=30)

        self.title_lbl = tk.Label(center, text="Enter New Spice Name", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR)
        self.title_lbl.pack(pady=10)

        self.entry = tk.Entry(center, textvariable=self.new_name_var, font=FONT_HEADER, bg=CARD_COLOR, fg=TEXT_COLOR, insertbackground="white")
        self.entry.pack(pady=10, fill="x")

        tk.Button(center, text="Show Touch Keyboard", font=FONT_BODY, bg="#333", fg="white",
                  command=lambda: VirtualKeyboard(self, self.new_name_var, "Spice Name")).pack(pady=5)

        create_nav_btn(center, "Save & Reset Capacity", self.save_spice, bg=ACCENT_COLOR, fg="white").pack(pady=15)

    def on_show(self):
        slot = self.controller.target_slot_to_replace
        current = self.controller.spices[slot]['name']
        self.title_lbl.config(text=f"Replace Slot {slot} (Current: {current})")
        self.new_name_var.set("")

    def save_spice(self):
        name = self.new_name_var.get().strip()
        if name:
            slot = self.controller.target_slot_to_replace
            self.controller.spices[slot] = {"name": name, "current": self.controller.max_capacity}
            self.controller.show_frame("IndividualSpicesView")
        else:
            messagebox.showwarning("Empty Name", "Please enter a valid spice name.")


# --- 4. Seasonings Hub & Creator ---
class SeasoningsView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=6, padx=5)
        create_nav_btn(side, "+ Add New", lambda: controller.show_frame("SeasoningSelectSpicesView"), bg=ACCENT_COLOR).pack(fill="x", pady=6, padx=5)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    def on_show(self):
        for w in self.body.winfo_children():
            w.destroy()

        tk.Label(self.body, text="Pre-Mixed Seasoning Blends", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w", pady=5)

        cards = tk.Frame(self.body, bg=BG_COLOR)
        cards.pack(fill="both", expand=True)

        row, col = 0, 0
        for name in self.controller.seasonings.keys():
            btn = tk.Button(cards, text=name, font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, relief="ridge",
                            command=lambda s=name: self.dispense_seasoning(s))
            btn.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
            cards.grid_columnconfigure(col, weight=1)
            cards.grid_rowconfigure(row, weight=1)
            col += 1
            if col > 2:
                col = 0
                row += 1

    def dispense_seasoning(self, name):
        self.controller.selected_item = name
        self.controller.selected_is_seasoning = True
        self.controller.show_frame("DispensePrepView")


class SeasoningSelectSpicesView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.selected_slots = set()

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Cancel", lambda: controller.show_frame("SeasoningsView")).pack(fill="x", pady=6, padx=5)
        create_nav_btn(side, "Next: Ratios", self.proceed, bg=ACCENT_COLOR).pack(fill="x", pady=6, padx=5)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    def on_show(self):
        self.selected_slots.clear()
        for w in self.body.winfo_children():
            w.destroy()

        tk.Label(self.body, text="Select Spices to Include in Blend", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w", pady=5)
        cards = tk.Frame(self.body, bg=BG_COLOR)
        cards.pack(fill="both", expand=True)

        self.btn_refs = {}
        for slot_id, data in self.controller.spices.items():
            r = 0 if slot_id <= 4 else 1
            c = (slot_id - 1) % 4
            btn = tk.Button(cards, text=data['name'], font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, relief="groove",
                            command=lambda s=slot_id: self.toggle_selection(s))
            btn.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
            self.btn_refs[slot_id] = btn
            cards.grid_columnconfigure(c, weight=1)
            cards.grid_rowconfigure(r, weight=1)

    def toggle_selection(self, slot_id):
        if slot_id in self.selected_slots:
            self.selected_slots.remove(slot_id)
            self.btn_refs[slot_id].config(bg=CARD_COLOR)
        else:
            self.selected_slots.add(slot_id)
            self.btn_refs[slot_id].config(bg=ACCENT_COLOR)

    def proceed(self):
        if len(self.selected_slots) < 2:
            messagebox.showinfo("Select More", "A seasoning blend requires at least 2 spices.")
            return
        self.controller.temp_seasoning_slots = list(self.selected_slots)
        self.controller.show_frame("SeasoningRatiosView")


class SeasoningRatiosView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.name_var = tk.StringVar()
        self.sliders = {}

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Back", lambda: controller.show_frame("SeasoningSelectSpicesView")).pack(fill="x", pady=6, padx=5)
        create_nav_btn(side, "Save Blend", self.save_blend, bg=ACCENT_COLOR).pack(fill="x", pady=6, padx=5)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=10, pady=5)

    def on_show(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.sliders.clear()
        self.name_var.set("Custom Blend")

        top = tk.Frame(self.body, bg=BG_COLOR)
        top.pack(fill="x", pady=4)
        tk.Label(top, text="Blend Name:", font=FONT_BODY, bg=BG_COLOR, fg=TEXT_COLOR).pack(side="left", padx=5)
        tk.Entry(top, textvariable=self.name_var, font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR, insertbackground="white").pack(side="left", padx=5, fill="x", expand=True)
        tk.Button(top, text="KB", font=("Helvetica", 9), bg="#333", fg="white",
                  command=lambda: VirtualKeyboard(self, self.name_var, "Blend Name")).pack(side="left", padx=2)

        scroll_container = tk.Frame(self.body, bg=BG_COLOR)
        scroll_container.pack(fill="both", expand=True, pady=5)

        for slot_id in getattr(self.controller, 'temp_seasoning_slots', []):
            row = tk.Frame(scroll_container, bg=CARD_COLOR, pady=4, padx=8)
            row.pack(fill="x", pady=3)

            name = self.controller.spices[slot_id]['name']
            tk.Label(row, text=name, font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR, width=15, anchor="w").pack(side="left")

            scale = tk.Scale(row, from_=1, to=10, orient="horizontal", bg=CARD_COLOR, fg="white",
                             troughcolor="#333", highlightthickness=0)
            scale.set(5)
            scale.pack(side="left", fill="x", expand=True, padx=10)
            self.sliders[slot_id] = scale

    def save_blend(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("Name Missing", "Please provide a name for the blend.")
            return

        total_parts = sum(s.get() for s in self.sliders.values())
        ratios = {slot: (slider.get() / total_parts) for slot, slider in self.sliders.items()}

        self.controller.seasonings[name] = ratios
        self.controller.show_frame("SeasoningsView")


# --- 5. Dispense Quantity Selector (Logarithmic Acceleration) ---
class DispensePrepView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.grams = 5.0
        self.hold_start_time = None
        self.hold_job = None

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Cancel", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=6, padx=5)

        self.content = tk.Frame(self, bg=BG_COLOR)
        self.content.pack(side="right", fill="both", expand=True, padx=10, pady=10)

        self.title_lbl = tk.Label(self.content, text="", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR)
        self.title_lbl.pack(pady=5)

        qty_box = tk.Frame(self.content, bg=CARD_COLOR, pady=15, padx=20)
        qty_box.pack(pady=10)

        self.down_btn = tk.Button(qty_box, text="▼", font=("Helvetica", 20), bg="#333", fg="white", width=4, relief="flat")
        self.down_btn.pack(side="left", padx=15)
        self.down_btn.bind("<ButtonPress-1>", lambda e: self.start_adjust(-1))
        self.down_btn.bind("<ButtonRelease-1>", lambda e: self.stop_adjust())

        self.qty_lbl = tk.Label(qty_box, text=f"{self.grams:.1f} g", font=FONT_LARGE_NUM, bg=CARD_COLOR, fg=ACCENT_COLOR, width=8)
        self.qty_lbl.pack(side="left", padx=15)

        self.up_btn = tk.Button(qty_box, text="▲", font=("Helvetica", 20), bg="#333", fg="white", width=4, relief="flat")
        self.up_btn.pack(side="left", padx=15)
        self.up_btn.bind("<ButtonPress-1>", lambda e: self.start_adjust(1))
        self.up_btn.bind("<ButtonRelease-1>", lambda e: self.stop_adjust())

        self.error_lbl = tk.Label(self.content, text="", font=FONT_BODY, bg=BG_COLOR, fg=ALERT_COLOR)
        self.error_lbl.pack(pady=4)

        self.dispense_btn = create_nav_btn(self.content, "DISPENSE", self.verify_and_dispense, bg=ACCENT_COLOR, width=20, height=2)
        self.dispense_btn.pack(pady=10)

    def on_show(self):
        item = self.controller.selected_item
        self.title_lbl.config(text=f"Dispensing: {item if self.controller.selected_is_seasoning else self.controller.spices[item]['name']}")
        self.grams = 5.0
        self.update_label()
        self.error_lbl.config(text="")

    def update_label(self):
        self.qty_lbl.config(text=f"{self.grams:.1f} g")

    def start_adjust(self, direction):
        self.hold_start_time = time.time()
        self.apply_step(direction)

    def apply_step(self, direction):
        held_duration = time.time() - self.hold_start_time
        delta = 0.5 * (2.0 ** min(int(held_duration / 0.8), 5))
        self.grams = max(0.5, round(self.grams + (delta * direction), 1))
        self.update_label()
        self.hold_job = self.after(150, lambda: self.apply_step(direction))

    def stop_adjust(self):
        if self.hold_job:
            self.after_cancel(self.hold_job)
            self.hold_job = None

    def verify_and_dispense(self):
        requirements = {}
        if not self.controller.selected_is_seasoning:
            requirements[self.controller.selected_item] = self.grams
        else:
            blend = self.controller.seasonings[self.controller.selected_item]
            for slot, ratio in blend.items():
                requirements[slot] = self.grams * ratio

        for slot, needed in requirements.items():
            if self.controller.spices[slot]["current"] < needed:
                self.error_lbl.config(
                    text=f"INSUFFICIENT SPICE: {self.controller.spices[slot]['name']}\nNeeds {needed:.1f}g, only {self.controller.spices[slot]['current']:.1f}g left!"
                )
                return

        self.controller.active_dispense_targets = requirements
        self.controller.show_frame("DispensingProgressView")


# --- 6. Live Sequential Dispensing Progress ---
class DispensingProgressView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.bars = {}
        self.sequential_queue = []
        self.current_slot = None
        self.slot_progress = 0.0

        self.status_title = tk.Label(self, text="Dispensing in Progress...", font=FONT_HEADER, bg=BG_COLOR, fg=ACCENT_COLOR)
        self.status_title.pack(pady=6)

        # Canister Progress Display (Wireframe Slide 9)
        self.bar_container = tk.Frame(self, bg=BG_COLOR)
        self.bar_container.pack(fill="both", expand=True, padx=10, pady=5)

        for slot_id in range(1, 8):
            col = tk.Frame(self.bar_container, bg=CARD_COLOR, padx=3, pady=5)
            col.pack(side="left", fill="both", expand=True, padx=3)

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=50, height=220)
            canvas.pack(fill="both", expand=True, pady=4)

            name_lbl = tk.Label(col, text="", font=("Helvetica", 9, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=70)
            name_lbl.pack(side="bottom")

            self.bars[slot_id] = {"canvas": canvas, "label": name_lbl}

        self.cancel_btn = tk.Button(self, text="CANCEL DISPENSING", font=FONT_BTN, bg=ALERT_COLOR, fg="white",
                                    relief="flat", command=self.cancel_dispense, height=2)
        self.cancel_btn.pack(fill="x", padx=15, pady=8)

    def on_show(self):
        self.cancel_btn.config(state="normal", text="CANCEL DISPENSING")

        # Initialize visual canisters
        for slot_id, widgets in self.bars.items():
            name = self.controller.spices[slot_id]['name']
            widgets["label"].config(text=name)
            self.draw_progress(widgets["canvas"], 0.0, active=False)

        # Build sequential queue
        self.sequential_queue = list(self.controller.active_dispense_targets.keys())
        self.start_next_spice()

    def draw_progress(self, canvas, percentage, active=True):
        canvas.delete("all")
        h = canvas.winfo_height() or 220
        w = canvas.winfo_width() or 80
        color = ACCENT_COLOR if active else "#444"

        fill_h = h * (percentage / 100.0)
        canvas.create_rectangle(0, h - fill_h, w, h, fill=color, outline="")

    def start_next_spice(self):
        if not self.sequential_queue:
            self.complete_dispense()
            return

        self.current_slot = self.sequential_queue.pop(0)
        self.slot_progress = 0.0
        current_name = self.controller.spices[self.current_slot]['name']
        amount = self.controller.active_dispense_targets[self.current_slot]
        self.status_title.config(text=f"Dispensing {current_name} ({amount:.1f}g)...")
        self.step_current_spice()

    def step_current_spice(self):
        if self.slot_progress >= 100.0:
            # Mark current canister complete and deduct inventory
            self.draw_progress(self.bars[self.current_slot]["canvas"], 100.0, active=True)
            needed = self.controller.active_dispense_targets[self.current_slot]
            self.controller.spices[self.current_slot]["current"] = max(0.0, self.controller.spices[self.current_slot]["current"] - needed)
            
            # Brief pause before starting the next canister
            self.dispense_timer = self.after(300, self.start_next_spice)
            return

        self.slot_progress += 4.0
        self.draw_progress(self.bars[self.current_slot]["canvas"], self.slot_progress, active=True)
        self.dispense_timer = self.after(60, self.step_current_spice)

    def cancel_dispense(self):
        if hasattr(self, 'dispense_timer'):
            self.after_cancel(self.dispense_timer)

        # Deduct partial amount from the currently dispensing slot
        if self.current_slot and self.slot_progress < 100.0:
            partial_fraction = self.slot_progress / 100.0
            needed = self.controller.active_dispense_targets[self.current_slot]
            self.controller.spices[self.current_slot]["current"] -= (needed * partial_fraction)

        messagebox.showinfo("Cancelled", "Dispensing interrupted. Sequential sequence halted.")
        self.controller.show_frame("HomeView")

    def complete_dispense(self):
        self.status_title.config(text="Dispense Complete!")
        messagebox.showinfo("Success", "All spices dispensed sequentially!")
        self.controller.show_frame("HomeView")


# --- 7. Dedicated Current Capacity View ---
class CapacityView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=6, padx=5)
        
        # Dedicated Tare Button on Capacity screen
        create_nav_btn(side, "Tare Scales\n(Reset 100g)", self.on_tare, bg=ACCENT_COLOR).pack(fill="x", pady=6, padx=5)

        self.container = tk.Frame(self, bg=BG_COLOR)
        self.container.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    def on_show(self):
        for w in self.container.winfo_children():
            w.destroy()

        top_bar = tk.Frame(self.container, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=4)
        tk.Label(top_bar, text="Current Canister Levels", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(side="left")

        rack = tk.Frame(self.container, bg=BG_COLOR)
        rack.pack(fill="both", expand=True, pady=10)

        for slot_id, s in self.controller.spices.items():
            pct = (s["current"] / self.controller.max_capacity) * 100.0
            col = tk.Frame(rack, bg=CARD_COLOR, padx=4, pady=6)
            col.pack(side="left", fill="both", expand=True, padx=3)

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=50, height=180)
            canvas.pack(fill="both", expand=True, pady=4)

            bar_color = ALERT_COLOR if pct < 20 else SUCCESS_COLOR
            h = 180
            fill_h = h * (pct / 100.0)
            canvas.create_rectangle(0, h - fill_h, 80, h, fill=bar_color, outline="")

            tk.Label(col, text=f"{pct:.0f}%\n({s['current']:.0f}g)", font=("Helvetica", 9), bg=CARD_COLOR, fg=TEXT_MUTED).pack()
            tk.Label(col, text=s["name"], font=("Helvetica", 9, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=70).pack(side="bottom")

    def on_tare(self):
        self.controller.tare_scales()
        self.on_show()
        messagebox.showinfo("Tare Complete", "All scales calibrated and reset to 100.0g.")


# --- 8. Creative Settings View ---
class SettingsView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=6, padx=5)

        body = tk.Frame(self, bg=BG_COLOR)
        body.pack(side="right", fill="both", expand=True, padx=20, pady=15)

        tk.Label(body, text="Machine Diagnostics & Maintenance", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w", pady=5)

        grid = tk.Frame(body, bg=BG_COLOR)
        grid.pack(fill="both", expand=True, pady=10)

        tk.Button(grid, text="Tare Scales / Zero Load Cells\n(Reset All to 100g)", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=self.handle_tare).grid(row=0, column=0, padx=10, pady=10, sticky="nsew")

        tk.Button(grid, text="Purge / Clean Motors", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=lambda: messagebox.showinfo("Cleaning Cycle", "Running 5-second pulse purge across all augers...")).grid(row=0, column=1, padx=10, pady=10, sticky="nsew")

        tk.Button(grid, text="Motor Sequence Mode:\nSEQUENTIAL (Active)", font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR,
                  command=lambda: messagebox.showinfo("Sequence Mode", "Sequential mode is locked to prevent motor power draw spikes.")).grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

        tk.Button(grid, text="System Info (Pi Diagnostics)", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=lambda: messagebox.showinfo("Hardware", "Host: Raspberry Pi\nResolution: 800x480\nMotor Driver: I2C (Simulated)")).grid(row=1, column=1, padx=10, pady=10, sticky="nsew")

        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        grid.grid_rowconfigure(0, weight=1)
        grid.grid_rowconfigure(1, weight=1)

    def handle_tare(self):
        self.controller.tare_scales()
        messagebox.showinfo("Calibration", "Zero point calibrated. All canisters reset to 100.0g.")


if __name__ == "__main__":
    app = SpiceApp()
    app.mainloop()