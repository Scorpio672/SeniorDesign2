import os
import json
import tkinter as tk
from tkinter import messagebox
import time

# Import our hardware backend
import spice_backend

# Initialize the hardware pins via the backend
spice_backend.init_hardware()

# --- Rack Architecture Constants ---
NUM_LEVELS = 3
SLOTS_PER_LEVEL = 8
MAX_CAPACITY = 100.0

# --- Touchscreen Color Palette & Fonts ---
BG_COLOR = "#121212"
CARD_COLOR = "#1E1E1E"
ACCENT_COLOR = "#FF6F00"
TEXT_COLOR = "#FFFFFF"
TEXT_MUTED = "#B0BEC5"
ALERT_COLOR = "#D32F2F"
SUCCESS_COLOR = "#388E3C"
TAB_INACTIVE = "#2C2C2C"

FONT_HEADER = ("Helvetica", 15, "bold")
FONT_SUBHEADER = ("Helvetica", 12, "bold")
FONT_BODY = ("Helvetica", 10)
FONT_BTN = ("Helvetica", 10, "bold")
FONT_LARGE_NUM = ("Helvetica", 28, "bold")

DEFAULT_STARTER_SPICES = [
    "Chili Powder",
    "Cumin",
    "Garlic Powder",
    "Oregano",
    "Basil",
    "Black Pepper",
    "Turmeric"
]


def is_empty_name(name):
    return not name or name.strip().upper().startswith("EMPTY")


def empty_key(level, location):
    return f"EMPTY_L{level}_S{location}"


class VirtualKeyboard(tk.Toplevel):
    def __init__(self, parent, target_var, title="Enter Text"):
        super().__init__(parent)
        self.target_var = target_var
        self.title(title)
        self.geometry("780x260+10+210")
        self.configure(bg=CARD_COLOR)
        self.transient(parent)
        self.grab_set()

        # Added '.' to support decimal calibration weights (e.g., 64.1)
        keys = [
            ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '.', 'Back'],
            ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
            ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'],
            ['Z', 'X', 'C', 'V', 'B', 'N', 'M', 'Space', 'Done']
        ]

        for row in keys:
            f = tk.Frame(self, bg=CARD_COLOR)
            f.pack(expand=True, fill="both", padx=5, pady=2)
            for k in row:
                btn_width = 7 if k in ['Back', 'Space', 'Done'] else 4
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

        self.max_capacity = MAX_CAPACITY

        # Spices dictionary keyed by unique spice name (or EMPTY_L{lvl}_S{loc})
        # Value format: {"weight": float, "level": int (1-3), "location": int (1-8)}
        self.spices = {}
        self.init_default_spices()

        self.seasonings = {
            "Taco Seasoning": {
                "Chili Powder": 0.4,
                "Cumin": 0.3,
                "Garlic Powder": 0.2,
                "Oregano": 0.1
            },
            "Italian Blend": {
                "Basil": 0.6,
                "Oregano": 0.4
            },
            "Curry Base": {
                "Cumin": 0.5,
                "Turmeric": 0.5
            },
            "Steak Rub": {
                "Black Pepper": 0.6,
                "Garlic Powder": 0.4
            }
        }

        # Calibration dictionary keyed by sensor ID ("BASE" or "L{lvl}_S{loc}")
        # Format: {"offset": float, "scale": float} where grams = (raw - offset) / scale
        self.calibrations = {}
        self.init_default_calibrations()

        self.selected_item = None
        self.selected_is_seasoning = False
        self.target_slot_to_replace = None  # Tuple: (level, location)
        self.spice_to_move = None           # String: spice name
        self.active_dispense_targets = {}

        self.container = tk.Frame(self, bg=BG_COLOR)
        self.container.pack(fill="both", expand=True)

        self.frames = {}
        for F in (InitialSetupView, HomeView, IndividualSpicesView, ReplaceSpiceSelectView,
                  ReplaceSpiceInputView, MoveSpiceView, SeasoningsView, SeasoningSelectSpicesView,
                  SeasoningRatiosView, DispensePrepView, DispensingProgressView,
                  CapacityView, SettingsView, LoadCellDebugView):
            page_name = F.__name__
            frame = F(parent=self.container, controller=self)
            self.frames[page_name] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)

        if os.path.exists(spice_backend.CONFIG_FILE):
            self.load_config()
            self.show_frame("HomeView")
        else:
            self.show_frame("InitialSetupView")

    def init_default_calibrations(self):
        self.calibrations["BASE"] = {"offset": 0.0, "scale": 1.0}
        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                self.calibrations[f"L{lvl}_S{loc}"] = {"offset": 0.0, "scale": 1.0}

    def get_sensor_calibration(self, sensor_key):
        if sensor_key not in self.calibrations:
            self.calibrations[sensor_key] = {"offset": 0.0, "scale": 1.0}
        return self.calibrations[sensor_key]

    def raw_to_grams(self, raw_val, sensor_key):
        cal = self.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        scale = cal.get("scale", 1.0)
        if abs(scale) < 1e-9:
            scale = 1.0
        return (raw_val - offset) / scale

    def init_default_spices(self):
        self.spices.clear()
        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                if lvl == 1 and loc <= len(DEFAULT_STARTER_SPICES):
                    spice_name = DEFAULT_STARTER_SPICES[loc - 1]
                    self.spices[spice_name] = {
                        "weight": self.max_capacity,
                        "level": lvl,
                        "location": loc
                    }
                else:
                    self.spices[empty_key(lvl, loc)] = {
                        "weight": 0.0,
                        "level": lvl,
                        "location": loc
                    }

    def ensure_all_slots_populated(self):
        """Guarantees every (level, location) coordinate has an entry in self.spices."""
        occupied = set()
        for name, data in list(self.spices.items()):
            coord = (data["level"], data["location"])
            if coord in occupied:
                del self.spices[name]
            else:
                occupied.add(coord)

        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                if (lvl, loc) not in occupied:
                    self.spices[empty_key(lvl, loc)] = {
                        "weight": 0.0,
                        "level": lvl,
                        "location": loc
                    }

    def show_frame(self, page_name):
        frame = self.frames[page_name]
        if hasattr(frame, "on_show"):
            frame.on_show()
        frame.tkraise()

    def is_ingredient_available(self, ingredient_name):
        """Returns True if the named ingredient is currently loaded on the rack with weight > 0."""
        if is_empty_name(ingredient_name):
            return False
        for name, data in self.spices.items():
            if name.lower() == ingredient_name.lower() and not is_empty_name(name):
                return data["weight"] > 0.0
        return False

    def get_loaded_spice_key(self, ingredient_name):
        """Finds the exact dictionary key in self.spices matching ingredient_name (case-insensitive)."""
        for name in self.spices.keys():
            if not is_empty_name(name) and name.lower() == ingredient_name.lower():
                return name
        return None

    def get_missing_ingredients(self, blend_name):
        """Returns a list of ingredient names required by blend_name that are not currently on the rack."""
        blend = self.seasonings.get(blend_name, {})
        missing = []
        for ingredient_name in blend.keys():
            loaded_key = self.get_loaded_spice_key(ingredient_name)
            if not loaded_key:
                missing.append(ingredient_name)
        return missing

    def get_spice_at(self, level, location):
        """Returns (name, data) for a given (level, location)."""
        for name, data in self.spices.items():
            if data.get("level") == level and data.get("location") == location:
                return name, data
        return None, None

    def set_spice_at(self, level, location, new_name, weight=None):
        """Sets or overwrites the spice at (level, location), handling duplicates cleanly."""
        old_name, _ = self.get_spice_at(level, location)
        if old_name and old_name in self.spices:
            del self.spices[old_name]

        clean_name = new_name.strip()
        if is_empty_name(clean_name):
            key = empty_key(level, location)
            self.spices[key] = {"weight": 0.0, "level": level, "location": location}
            return key

        base_name = clean_name
        suffix = 2
        while clean_name in self.spices:
            clean_name = f"{base_name} ({suffix})"
            suffix += 1

        final_weight = self.max_capacity if weight is None else float(weight)
        self.spices[clean_name] = {
            "weight": final_weight,
            "level": int(level),
            "location": int(location)
        }
        return clean_name

    def move_spice(self, spice_name, target_level, target_location):
        """
        Moves spice_name from its old (level, location) to (target_level, target_location),
        overwriting whatever was at the target location and setting the old location to EMPTY.
        """
        if spice_name not in self.spices:
            return False

        spice_data = self.spices[spice_name]
        old_level = spice_data["level"]
        old_location = spice_data["location"]
        current_weight = spice_data["weight"]

        if old_level == target_level and old_location == target_location:
            return True

        occupant_name, _ = self.get_spice_at(target_level, target_location)
        if occupant_name and occupant_name in self.spices:
            del self.spices[occupant_name]

        self.spices[spice_name] = {
            "weight": current_weight,
            "level": int(target_level),
            "location": int(target_location)
        }

        self.spices[empty_key(old_level, old_location)] = {
            "weight": 0.0,
            "level": old_level,
            "location": old_location
        }

        self.save_config()
        return True

    def load_config(self):
        try:
            with open(spice_backend.CONFIG_FILE, "r") as f:
                data = json.load(f)

            new_spices = {}
            if isinstance(data, dict) and "spices" in data and isinstance(data["spices"], list):
                for entry in data["spices"]:
                    name = entry.get("name", "EMPTY")
                    lvl = int(entry.get("level", 1))
                    loc = int(entry.get("location", 1))
                    weight = float(entry.get("weight", 0.0 if is_empty_name(name) else self.max_capacity))
                    key = empty_key(lvl, loc) if is_empty_name(name) else name
                    new_spices[key] = {"weight": weight, "level": lvl, "location": loc}

                if "seasonings" in data and isinstance(data["seasonings"], dict):
                    self.seasonings = data["seasonings"]

                if "calibrations" in data and isinstance(data["calibrations"], dict):
                    for k, v in data["calibrations"].items():
                        if isinstance(v, dict):
                            self.calibrations[k] = {
                                "offset": float(v.get("offset", 0.0)),
                                "scale": float(v.get("scale", 1.0))
                            }
            else:
                for slot_str, name in data.items():
                    slot_id = int(slot_str)
                    lvl = ((slot_id - 1) // SLOTS_PER_LEVEL) + 1
                    loc = ((slot_id - 1) % SLOTS_PER_LEVEL) + 1
                    if is_empty_name(name):
                        new_spices[empty_key(lvl, loc)] = {"weight": 0.0, "level": lvl, "location": loc}
                    else:
                        new_spices[name] = {"weight": self.max_capacity, "level": lvl, "location": loc}

            self.spices = new_spices
            self.ensure_all_slots_populated()
        except Exception as e:
            messagebox.showerror("Config Error", f"Failed to load {spice_backend.CONFIG_FILE}: {e}")
            self.init_default_spices()

    def save_config(self):
        try:
            spice_list = []
            sorted_items = sorted(
                self.spices.items(),
                key=lambda item: (item[1]["level"], item[1]["location"])
            )
            for name, info in sorted_items:
                saved_name = "EMPTY" if is_empty_name(name) else name
                spice_list.append({
                    "name": saved_name,
                    "level": info["level"],
                    "location": info["location"],
                    "weight": round(info["weight"], 2)
                })

            payload = {
                "spices": spice_list,
                "seasonings": self.seasonings,
                "calibrations": self.calibrations
            }
            with open(spice_backend.CONFIG_FILE, "w") as f:
                json.dump(payload, f, indent=4)
        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save config: {e}")

    def get_low_spices(self):
        lows = []
        sorted_items = sorted(
            self.spices.items(),
            key=lambda item: (item[1]["level"], item[1]["location"])
        )
        for name, s in sorted_items:
            if not is_empty_name(name) and (s["weight"] / self.max_capacity) < 0.2:
                lows.append(f"{name} ({s['weight']:.1f}g left)")
        return lows

    def tare_scales(self):
        for name, s in self.spices.items():
            if not is_empty_name(name):
                s["weight"] = self.max_capacity
        self.save_config()


def create_nav_btn(parent, text, command, bg="#2A2A2A", fg="white", width=12, height=2):
    return tk.Button(parent, text=text, font=FONT_BTN, bg=bg, fg=fg,
                     activebackground=ACCENT_COLOR, relief="flat",
                     command=command, width=width, height=height, bd=0)


def create_level_tabs(parent, current_level, on_select_callback):
    """Creates a clean 3-Level tab selector bar for 800x480 views."""
    bar = tk.Frame(parent, bg=BG_COLOR)
    for lvl in range(1, NUM_LEVELS + 1):
        is_active = (lvl == current_level)
        btn = tk.Button(
            bar,
            text=f"Level {lvl}",
            font=FONT_BTN,
            bg=ACCENT_COLOR if is_active else TAB_INACTIVE,
            fg="white",
            activebackground=ACCENT_COLOR,
            relief="flat",
            width=10,
            pady=4,
            command=lambda l=lvl: on_select_callback(l)
        )
        btn.pack(side="left", padx=4)
    return bar


# --- Initial Setup View (Tabbed for 3 Levels x 8 Slots) ---
class InitialSetupView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1
        self.slot_vars = {}
        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                self.slot_vars[(lvl, loc)] = tk.StringVar(value="EMPTY")

        header = tk.Frame(self, bg=BG_COLOR)
        header.pack(fill="x", padx=15, pady=4)
        tk.Label(header, text="Canister Configuration", font=FONT_HEADER, bg=BG_COLOR, fg=ACCENT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(header, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.form_frame = tk.Frame(self, bg=CARD_COLOR, padx=10, pady=6)
        self.form_frame.pack(fill="both", expand=True, padx=15, pady=2)

        bottom = tk.Frame(self, bg=BG_COLOR)
        bottom.pack(fill="x", padx=15, pady=6)

        self.save_btn = tk.Button(bottom, text="SAVE ALL LEVELS & START", font=FONT_BTN, bg=ACCENT_COLOR, fg="white",
                                  relief="flat", height=2, command=self.save_and_continue)
        self.save_btn.pack(fill="x")

    def on_show(self):
        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                name, _ = self.controller.get_spice_at(lvl, loc)
                display = "EMPTY" if is_empty_name(name) else name
                self.slot_vars[(lvl, loc)].set(display)
        self.switch_level(1)

    def switch_level(self, level):
        self.current_level = level
        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()

        for w in self.form_frame.winfo_children():
            w.destroy()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            r = (loc - 1) % 4
            c = 0 if loc <= 4 else 1
            var = self.slot_vars[(self.current_level, loc)]

            cell = tk.Frame(self.form_frame, bg=CARD_COLOR, padx=6, pady=4)
            cell.grid(row=r, column=c, sticky="nsew", padx=4, pady=3)

            tk.Label(cell, text=f"L{self.current_level} Slot {loc}:", font=FONT_BTN,
                     bg=CARD_COLOR, fg=TEXT_COLOR, width=9, anchor="w").pack(side="left")

            entry = tk.Entry(cell, textvariable=var, font=FONT_BODY, bg="#2A2A2A", fg="white",
                             insertbackground="white", width=14)
            entry.pack(side="left", fill="x", expand=True, padx=3)

            tk.Button(cell, text="KB", font=("Helvetica", 8, "bold"), bg="#444", fg="white",
                      relief="flat", width=3,
                      command=lambda v=var, l=self.current_level, s=loc: VirtualKeyboard(
                          self, v, f"Level {l} Slot {s} Name")).pack(side="left", padx=2)

            tk.Button(cell, text="EMPTY", font=("Helvetica", 8, "bold"), bg="#37474F", fg="#FF8A80",
                      relief="flat", width=5,
                      command=lambda v=var: v.set("EMPTY")).pack(side="left", padx=2)

        for r_idx in range(4):
            self.form_frame.grid_rowconfigure(r_idx, weight=1)
        self.form_frame.grid_columnconfigure(0, weight=1)
        self.form_frame.grid_columnconfigure(1, weight=1)

    def save_and_continue(self):
        old_weights = {
            name: data["weight"]
            for name, data in self.controller.spices.items()
            if not is_empty_name(name)
        }
        self.controller.spices.clear()

        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                raw_name = self.slot_vars[(lvl, loc)].get().strip()
                if is_empty_name(raw_name):
                    self.controller.set_spice_at(lvl, loc, "EMPTY", weight=0.0)
                else:
                    preserved_weight = old_weights.get(raw_name, self.controller.max_capacity)
                    self.controller.set_spice_at(lvl, loc, raw_name, weight=preserved_weight)

        self.controller.save_config()
        messagebox.showinfo("Config Saved", f"All {NUM_LEVELS} levels saved to {spice_backend.CONFIG_FILE}.")
        self.controller.show_frame("HomeView")


# --- Home View ---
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

        tk.Label(dash, text="Spice Rack Station (3-Level System)", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w")

        self.alert_card = tk.LabelFrame(dash, text=" Alerts & Notifications ", font=FONT_SUBHEADER,
                                        bg=CARD_COLOR, fg=ALERT_COLOR, padx=10, pady=10)
        self.alert_card.pack(fill="x", pady=10)

        self.alert_label = tk.Label(self.alert_card, text="", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR, justify="left")
        self.alert_label.pack(anchor="w")

        status_box = tk.LabelFrame(dash, text=" System Status ", font=FONT_SUBHEADER,
                                   bg=CARD_COLOR, fg=ACCENT_COLOR, padx=10, pady=10)
        status_box.pack(fill="both", expand=True)

        self.status_lbl = tk.Label(status_box, text="", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_MUTED, justify="left")
        self.status_lbl.pack(anchor="w")

    def on_show(self):
        lows = self.controller.get_low_spices()
        if lows:
            shown = lows[:5]
            extra = f"\n...and {len(lows) - 5} more" if len(lows) > 5 else ""
            self.alert_label.config(text="Low spice weight (<20g):\n- " + "\n- ".join(shown) + extra, fg="#FF8A80")
        else:
            self.alert_label.config(text="All active spice canisters adequately filled.", fg=SUCCESS_COLOR)

        total_slots = NUM_LEVELS * SLOTS_PER_LEVEL
        active_count = sum(1 for name in self.controller.spices.keys() if not is_empty_name(name))
        hw_mode = "Hardware Connected (Pi 5)" if spice_backend.HW_CONNECTED else "Simulation Mode (Ubuntu/PC)"
        self.status_lbl.config(
            text=(
                f"Active Canisters: {active_count} of {total_slots} ({NUM_LEVELS} Levels x {SLOTS_PER_LEVEL} Slots)\n"
                f"Saved Blends: {len(self.controller.seasonings)}\n"
                f"Sensors: Canister MUX (GPIO {spice_backend.MUX_DT_PIN}) | Main Cup (GPIO {spice_backend.BASE_DT_PIN})\n"
                f"Backend Status: {hw_mode}"
            )
        )


# --- Individual Spices View ---
class IndividualSpicesView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)

        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=5, padx=5)
        create_nav_btn(side, "Change Spice", lambda: controller.show_frame("ReplaceSpiceSelectView")).pack(fill="x", pady=5, padx=5)
        create_nav_btn(side, "Move Spice", lambda: controller.show_frame("MoveSpiceView"), bg="#37474F").pack(fill="x", pady=5, padx=5)

        self.main_area = tk.Frame(self, bg=BG_COLOR)
        self.main_area.pack(side="right", fill="both", expand=True, padx=10, pady=8)

        top_bar = tk.Frame(self.main_area, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=2)
        tk.Label(top_bar, text="Select Spice to Dispense", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(top_bar, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.cards_frame = tk.Frame(self.main_area, bg=BG_COLOR)
        self.cards_frame.pack(fill="both", expand=True, pady=5)

    def on_show(self):
        self.switch_level(self.current_level)

    def switch_level(self, level):
        self.current_level = level
        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()

        for w in self.cards_frame.winfo_children():
            w.destroy()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            r = 0 if loc <= 4 else 1
            c = (loc - 1) % 4
            name, data = self.controller.get_spice_at(self.current_level, loc)
            empty = is_empty_name(name)

            if empty:
                display_text = f"L{self.current_level} - Slot {loc}\n[EMPTY]"
                btn_bg = "#222222"
                btn_state = "disabled"
            else:
                display_text = f"L{self.current_level} - Slot {loc}\n{name}\n\n{data['weight']:.1f}g"
                btn_bg = CARD_COLOR
                btn_state = "normal"

            btn = tk.Button(
                self.cards_frame, text=display_text, font=FONT_BTN, bg=btn_bg, fg=TEXT_COLOR,
                relief="ridge", bd=2, activebackground=ACCENT_COLOR, state=btn_state, wraplength=130,
                command=lambda n=name: self.select_spice(n)
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            self.cards_frame.grid_columnconfigure(c, weight=1)
            self.cards_frame.grid_rowconfigure(r, weight=1)

    def select_spice(self, name):
        self.controller.selected_item = name
        self.controller.selected_is_seasoning = False
        self.controller.show_frame("DispensePrepView")


# --- Change / Replace Spice Workflow ---
class ReplaceSpiceSelectView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Back", lambda: controller.show_frame("IndividualSpicesView")).pack(fill="x", pady=6, padx=5)

        self.content = tk.Frame(self, bg=BG_COLOR)
        self.content.pack(side="right", fill="both", expand=True, padx=10, pady=8)

        top_bar = tk.Frame(self.content, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=2)
        tk.Label(top_bar, text="Select Slot to Replace / Refill", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(top_bar, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.cards = tk.Frame(self.content, bg=BG_COLOR)
        self.cards.pack(fill="both", expand=True, pady=5)

    def on_show(self):
        self.switch_level(self.current_level)

    def switch_level(self, level):
        self.current_level = level
        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()

        for w in self.cards.winfo_children():
            w.destroy()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            r = 0 if loc <= 4 else 1
            c = (loc - 1) % 4
            name, _ = self.controller.get_spice_at(self.current_level, loc)
            display_name = "EMPTY" if is_empty_name(name) else name

            btn = tk.Button(
                self.cards, text=f"Level {self.current_level} - Slot {loc}\n\n{display_name}",
                font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, relief="ridge", wraplength=130,
                command=lambda l=self.current_level, s=loc: self.target_selected(l, s)
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            self.cards.grid_columnconfigure(c, weight=1)
            self.cards.grid_rowconfigure(r, weight=1)

    def target_selected(self, level, location):
        self.controller.target_slot_to_replace = (level, location)
        self.controller.show_frame("ReplaceSpiceInputView")


class ReplaceSpiceInputView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.new_name_var = tk.StringVar()
        self.new_weight_var = tk.StringVar(value="100.0")

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Cancel", lambda: controller.show_frame("ReplaceSpiceSelectView")).pack(fill="x", pady=6, padx=5)

        center = tk.Frame(self, bg=BG_COLOR)
        center.pack(side="right", fill="both", expand=True, padx=20, pady=20)

        self.title_lbl = tk.Label(center, text="Enter New Spice Name", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR)
        self.title_lbl.pack(pady=6)

        self.entry = tk.Entry(center, textvariable=self.new_name_var, font=FONT_HEADER, bg=CARD_COLOR, fg=TEXT_COLOR, insertbackground="white")
        self.entry.pack(pady=6, fill="x")

        btn_row = tk.Frame(center, bg=BG_COLOR)
        btn_row.pack(pady=4)

        tk.Button(btn_row, text="Keyboard", font=FONT_BODY, bg="#333", fg="white",
                  command=lambda: VirtualKeyboard(self, self.new_name_var, "Spice Name")).pack(side="left", padx=5)
        tk.Button(btn_row, text="Set EMPTY", font=FONT_BODY, bg="#37474F", fg="#FF8A80",
                  command=lambda: self.new_name_var.set("EMPTY")).pack(side="left", padx=5)

        weight_row = tk.Frame(center, bg=BG_COLOR)
        weight_row.pack(pady=8)
        tk.Label(weight_row, text="Initial Weight (g):", font=FONT_BODY, bg=BG_COLOR, fg=TEXT_MUTED).pack(side="left", padx=5)
        tk.Entry(weight_row, textvariable=self.new_weight_var, font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR,
                 insertbackground="white", width=8).pack(side="left", padx=5)
        tk.Button(weight_row, text="KB", font=FONT_BODY, bg="#333", fg="white",
                  command=lambda: VirtualKeyboard(self, self.new_weight_var, "Weight (g)")).pack(side="left", padx=4)

        create_nav_btn(center, "Save & Update Config", self.save_spice, bg=ACCENT_COLOR, fg="white", width=22).pack(pady=12)

    def on_show(self):
        lvl, loc = self.controller.target_slot_to_replace
        current_name, data = self.controller.get_spice_at(lvl, loc)
        display_name = "EMPTY" if is_empty_name(current_name) else current_name
        self.title_lbl.config(text=f"Level {lvl}, Slot {loc} (Current: {display_name})")
        self.new_name_var.set("" if is_empty_name(current_name) else current_name)
        default_w = self.controller.max_capacity if is_empty_name(current_name) else data["weight"]
        self.new_weight_var.set(f"{default_w:.1f}")

    def save_spice(self):
        new_name = self.new_name_var.get().strip()
        if not new_name:
            messagebox.showwarning("Empty Name", "Please enter a spice name or click Set EMPTY.")
            return

        try:
            weight = float(self.new_weight_var.get().strip())
            weight = max(0.0, min(self.controller.max_capacity, weight))
        except ValueError:
            weight = self.controller.max_capacity

        lvl, loc = self.controller.target_slot_to_replace
        if is_empty_name(new_name):
            self.controller.set_spice_at(lvl, loc, "EMPTY", weight=0.0)
        else:
            self.controller.set_spice_at(lvl, loc, new_name, weight=weight)

        self.controller.save_config()
        self.controller.show_frame("IndividualSpicesView")


# --- Move Spice View ---
class MoveSpiceView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1
        self.selected_source_spice = None

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Back", lambda: controller.show_frame("IndividualSpicesView")).pack(fill="x", pady=6, padx=5)
        self.reset_btn = create_nav_btn(side, "Reset Selection", self.reset_selection, bg="#37474F")
        self.reset_btn.pack(fill="x", pady=6, padx=5)

        self.content = tk.Frame(self, bg=BG_COLOR)
        self.content.pack(side="right", fill="both", expand=True, padx=10, pady=8)

        top_bar = tk.Frame(self.content, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=2)
        self.prompt_lbl = tk.Label(top_bar, text="Step 1: Select Spice to Move", font=FONT_SUBHEADER, bg=BG_COLOR, fg=ACCENT_COLOR)
        self.prompt_lbl.pack(side="left")

        self.tab_holder = tk.Frame(top_bar, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.cards = tk.Frame(self.content, bg=BG_COLOR)
        self.cards.pack(fill="both", expand=True, pady=5)

    def on_show(self):
        self.selected_source_spice = None
        self.current_level = 1
        self.refresh_ui()

    def reset_selection(self):
        self.selected_source_spice = None
        self.refresh_ui()

    def switch_level(self, level):
        self.current_level = level
        self.refresh_ui()

    def refresh_ui(self):
        if not self.selected_source_spice:
            self.prompt_lbl.config(text="Step 1: Tap an Active Spice to Move", fg=TEXT_COLOR)
        else:
            src_data = self.controller.spices[self.selected_source_spice]
            self.prompt_lbl.config(
                text=f"Step 2: Tap Destination for '{self.selected_source_spice}' (From L{src_data['level']}-S{src_data['location']})",
                fg=ACCENT_COLOR
            )

        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()

        for w in self.cards.winfo_children():
            w.destroy()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            r = 0 if loc <= 4 else 1
            c = (loc - 1) % 4
            name, data = self.controller.get_spice_at(self.current_level, loc)
            empty = is_empty_name(name)
            display_name = "EMPTY" if empty else f"{name}\n({data['weight']:.1f}g)"

            if not self.selected_source_spice:
                state = "disabled" if empty else "normal"
                bg = "#222222" if empty else CARD_COLOR
            else:
                state = "normal"
                bg = ACCENT_COLOR if name == self.selected_source_spice else CARD_COLOR

            btn = tk.Button(
                self.cards,
                text=f"L{self.current_level} - Slot {loc}\n\n{display_name}",
                font=FONT_BTN,
                bg=bg,
                fg=TEXT_COLOR,
                state=state,
                relief="ridge",
                wraplength=130,
                command=lambda l=self.current_level, s=loc, n=name: self.on_slot_clicked(l, s, n)
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            self.cards.grid_columnconfigure(c, weight=1)
            self.cards.grid_rowconfigure(r, weight=1)

    def on_slot_clicked(self, level, location, occupant_name):
        if not self.selected_source_spice:
            self.selected_source_spice = occupant_name
            self.refresh_ui()
            return

        if occupant_name == self.selected_source_spice:
            self.selected_source_spice = None
            self.refresh_ui()
            return

        src_name = self.selected_source_spice
        if not is_empty_name(occupant_name):
            confirm = messagebox.askyesno(
                "Confirm Overwrite",
                f"Move '{src_name}' to Level {level}, Slot {location}?\n\n"
                f"This will overwrite '{occupant_name}' currently at that location."
            )
            if not confirm:
                return

        self.controller.move_spice(src_name, level, location)
        messagebox.showinfo(
            "Location Updated",
            f"'{src_name}' moved to Level {level}, Slot {location}.\n"
            f"All saved mixtures using '{src_name}' will now dispense from its new location."
        )
        self.controller.show_frame("IndividualSpicesView")


# --- Seasonings Hub & Creator ---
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
        for name, recipe in self.controller.seasonings.items():
            ingredients = list(recipe.keys())
            missing = self.controller.get_missing_ingredients(name)

            ing_preview = ", ".join(ingredients[:3]) + ("..." if len(ingredients) > 3 else "")
            if missing:
                status_line = f"Missing: {', '.join(missing)}"
                fg_color = "#FF8A80"
            else:
                status_line = f"Ingredients: {ing_preview}"
                fg_color = TEXT_COLOR

            btn = tk.Button(
                cards,
                text=f"{name}\n\n{status_line}",
                font=FONT_BTN,
                bg=CARD_COLOR,
                fg=fg_color,
                relief="ridge",
                wraplength=185,
                command=lambda s=name: self.dispense_seasoning(s)
            )
            btn.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")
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
        self.selected_spices = set()
        self.current_level = 1

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Cancel", lambda: controller.show_frame("SeasoningsView")).pack(fill="x", pady=6, padx=5)
        create_nav_btn(side, "Next: Ratios", self.proceed, bg=ACCENT_COLOR).pack(fill="x", pady=6, padx=5)

        self.selected_lbl = tk.Label(side, text="Selected: 0", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_MUTED)
        self.selected_lbl.pack(pady=10)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=10, pady=8)

        top_bar = tk.Frame(self.body, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=2)
        tk.Label(top_bar, text="Select Spices for Blend", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(top_bar, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.cards = tk.Frame(self.body, bg=BG_COLOR)
        self.cards.pack(fill="both", expand=True, pady=5)

    def on_show(self):
        self.selected_spices.clear()
        self.current_level = 1
        self.switch_level(1)

    def switch_level(self, level):
        self.current_level = level
        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()

        for w in self.cards.winfo_children():
            w.destroy()

        self.selected_lbl.config(text=f"Selected: {len(self.selected_spices)}")

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            r = 0 if loc <= 4 else 1
            c = (loc - 1) % 4
            name, _ = self.controller.get_spice_at(self.current_level, loc)
            empty = is_empty_name(name)
            is_sel = name in self.selected_spices

            btn_bg = "#222222" if empty else (ACCENT_COLOR if is_sel else CARD_COLOR)
            disp = "EMPTY" if empty else name

            btn = tk.Button(
                self.cards, text=disp, font=FONT_BTN,
                bg=btn_bg,
                fg="#777" if empty else TEXT_COLOR,
                state="disabled" if empty else "normal",
                relief="groove", wraplength=130,
                command=lambda n=name: self.toggle_selection(n)
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            self.cards.grid_columnconfigure(c, weight=1)
            self.cards.grid_rowconfigure(r, weight=1)

    def toggle_selection(self, name):
        if name in self.selected_spices:
            self.selected_spices.remove(name)
        else:
            self.selected_spices.add(name)
        self.switch_level(self.current_level)

    def proceed(self):
        if len(self.selected_spices) < 2:
            messagebox.showinfo("Select More", "A seasoning blend requires at least 2 active spices.")
            return
        self.controller.temp_seasoning_spices = list(self.selected_spices)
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

        for name in getattr(self.controller, 'temp_seasoning_spices', []):
            row = tk.Frame(scroll_container, bg=CARD_COLOR, pady=3, padx=8)
            row.pack(fill="x", pady=2)

            tk.Label(row, text=name, font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR, width=16, anchor="w").pack(side="left")

            scale = tk.Scale(row, from_=1, to=10, orient="horizontal", bg=CARD_COLOR, fg="white",
                             troughcolor="#333", highlightthickness=0)
            scale.set(5)
            scale.pack(side="left", fill="x", expand=True, padx=10)
            self.sliders[name] = scale

    def save_blend(self):
        blend_name = self.name_var.get().strip()
        if not blend_name:
            messagebox.showwarning("Name Missing", "Please provide a name for the blend.")
            return

        total_parts = sum(s.get() for s in self.sliders.values())
        ratios = {spice_name: round(slider.get() / total_parts, 4) for spice_name, slider in self.sliders.items()}

        self.controller.seasonings[blend_name] = ratios
        self.controller.save_config()
        self.controller.show_frame("SeasoningsView")


# --- Dispense Prep View ---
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
        self.title_lbl.pack(pady=4)

        self.loc_lbl = tk.Label(self.content, text="", font=FONT_BODY, bg=BG_COLOR, fg=TEXT_MUTED, wraplength=580)
        self.loc_lbl.pack(pady=2)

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

        self.error_lbl = tk.Label(self.content, text="", font=FONT_BODY, bg=BG_COLOR, fg=ALERT_COLOR, wraplength=580)
        self.error_lbl.pack(pady=4)

        self.dispense_btn = create_nav_btn(self.content, "DISPENSE", self.verify_and_dispense, bg=ACCENT_COLOR, width=20, height=2)
        self.dispense_btn.pack(pady=8)

    def on_show(self):
        item = self.controller.selected_item
        self.title_lbl.config(text=f"Dispensing: {item}")
        self.grams = 5.0
        self.update_label()
        self.error_lbl.config(text="")

        if not self.controller.selected_is_seasoning and item in self.controller.spices:
            d = self.controller.spices[item]
            self.loc_lbl.config(
                text=f"Available Weight: {d['weight']:.1f}g (Level {d['level']}, Slot {d['location']})"
            )
        else:
            blend = self.controller.seasonings.get(item, {})
            ing_list = [f"{s_name} ({int(ratio * 100)}%)" for s_name, ratio in blend.items()]
            self.loc_lbl.config(text="Recipe Ingredients: " + ", ".join(ing_list))

            missing = self.controller.get_missing_ingredients(item)
            if missing:
                self.error_lbl.config(
                    text=f"Missing Ingredient(s): {', '.join(missing)}"
                )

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
        if not self.controller.selected_is_seasoning:
            spice_name = self.controller.selected_item
            loaded_key = self.controller.get_loaded_spice_key(spice_name)
            if not loaded_key:
                self.error_lbl.config(text=f"Missing Ingredient: {spice_name} is not loaded on the rack!")
                return
            avail = self.controller.spices[loaded_key]["weight"]
            if avail < self.grams:
                self.error_lbl.config(
                    text=f"Insufficient {loaded_key}: Needs {self.grams:.1f}g, only {avail:.1f}g left!"
                )
                return
            self.controller.active_dispense_targets = {loaded_key: self.grams}
            self.controller.show_frame("DispensingProgressView")
            return

        blend = self.controller.seasonings[self.controller.selected_item]
        missing_ingredients = []
        insufficient_ingredients = []
        resolved_targets = {}

        for ingredient_name, ratio in blend.items():
            needed = self.grams * ratio
            loaded_key = self.controller.get_loaded_spice_key(ingredient_name)
            if not loaded_key:
                missing_ingredients.append(ingredient_name)
            else:
                avail = self.controller.spices[loaded_key]["weight"]
                if avail < needed:
                    insufficient_ingredients.append(
                        f"{loaded_key} (needs {needed:.1f}g, {avail:.1f}g left)"
                    )
                else:
                    resolved_targets[loaded_key] = needed

        if missing_ingredients:
            self.error_lbl.config(
                text=f"Cannot Dispense — Missing Ingredient(s): {', '.join(missing_ingredients)}"
            )
            return

        if insufficient_ingredients:
            self.error_lbl.config(
                text=f"Cannot Dispense — Insufficient Ingredient(s): {', '.join(insufficient_ingredients)}"
            )
            return

        self.controller.active_dispense_targets = resolved_targets
        self.controller.show_frame("DispensingProgressView")


# --- Live Sequential Dispensing Progress ---
class DispensingProgressView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.bars = []
        self.sequential_queue = []
        self.current_spice = None
        self.spice_progress = 0.0

        self.status_title = tk.Label(self, text="Dispensing in Progress...", font=FONT_HEADER, bg=BG_COLOR, fg=ACCENT_COLOR)
        self.status_title.pack(pady=6)

        self.hw_subtitle = tk.Label(self, text="", font=FONT_BODY, bg=BG_COLOR, fg=TEXT_MUTED)
        self.hw_subtitle.pack(pady=2)

        self.bar_container = tk.Frame(self, bg=BG_COLOR)
        self.bar_container.pack(fill="both", expand=True, padx=10, pady=5)

        self.cancel_btn = tk.Button(self, text="CANCEL DISPENSING", font=FONT_BTN, bg=ALERT_COLOR, fg="white",
                                    relief="flat", command=self.cancel_dispense, height=2)
        self.cancel_btn.pack(fill="x", padx=15, pady=8)

    def on_show(self):
        self.cancel_btn.config(state="normal", text="CANCEL DISPENSING")
        for w in self.bar_container.winfo_children():
            w.destroy()
        self.bars.clear()

        self.sequential_queue = list(self.controller.active_dispense_targets.keys())

        for spice_name in self.sequential_queue:
            data = self.controller.spices[spice_name]
            lvl, loc = data["level"], data["location"]
            needed = self.controller.active_dispense_targets[spice_name]

            col = tk.Frame(self.bar_container, bg=CARD_COLOR, padx=6, pady=6)
            col.pack(side="left", fill="both", expand=True, padx=4)

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=60, height=200)
            canvas.pack(fill="both", expand=True, pady=4)

            lbl_text = f"{spice_name}\nL{lvl} - Slot {loc}\n({needed:.1f}g)"
            name_lbl = tk.Label(col, text=lbl_text, font=("Helvetica", 10, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=110)
            name_lbl.pack(side="bottom")

            self.bars.append({"spice": spice_name, "canvas": canvas, "label": name_lbl})
            self.draw_progress(canvas, 0.0, active=False)

        self.start_next_spice()

    def get_bar_for_spice(self, spice_name):
        for b in self.bars:
            if b["spice"] == spice_name:
                return b
        return None

    def draw_progress(self, canvas, percentage, active=True):
        canvas.delete("all")
        h = canvas.winfo_height() or 200
        w = canvas.winfo_width() or 100
        color = ACCENT_COLOR if active else "#444"

        fill_h = h * (percentage / 100.0)
        canvas.create_rectangle(0, h - fill_h, w, h, fill=color, outline="")

    def start_next_spice(self):
        if not self.sequential_queue:
            self.complete_dispense()
            return

        self.current_spice = self.sequential_queue.pop(0)
        self.spice_progress = 0.0
        amount = self.controller.active_dispense_targets[self.current_spice]
        data = self.controller.spices[self.current_spice]
        lvl, loc = data["level"], data["location"]

        spice_backend.select_hardware_slot(lvl, loc)
        spice_backend.set_rumble(True)

        self.status_title.config(text=f"Dispensing {self.current_spice} ({amount:.1f}g)...")
        self.hw_subtitle.config(text=f"Active Hardware Route: Level {lvl} Token Enabled | MUX Slot {loc} (Binary {loc-1:03b})")
        self.step_current_spice()

    def step_current_spice(self):
        bar = self.get_bar_for_spice(self.current_spice)
        if self.spice_progress >= 100.0:
            if bar:
                self.draw_progress(bar["canvas"], 100.0, active=True)
            needed = self.controller.active_dispense_targets[self.current_spice]
            self.controller.spices[self.current_spice]["weight"] = max(
                0.0, self.controller.spices[self.current_spice]["weight"] - needed
            )
            spice_backend.set_rumble(False)
            self.dispense_timer = self.after(300, self.start_next_spice)
            return

        self.spice_progress += 4.0
        if bar:
            self.draw_progress(bar["canvas"], self.spice_progress, active=True)
        self.dispense_timer = self.after(60, self.step_current_spice)

    def cancel_dispense(self):
        if hasattr(self, 'dispense_timer'):
            self.after_cancel(self.dispense_timer)

        spice_backend.deactivate_hardware_slots()

        if self.current_spice and self.spice_progress < 100.0:
            partial_fraction = self.spice_progress / 100.0
            needed = self.controller.active_dispense_targets[self.current_spice]
            self.controller.spices[self.current_spice]["weight"] = max(
                0.0, self.controller.spices[self.current_spice]["weight"] - (needed * partial_fraction)
            )
        self.controller.save_config()

        messagebox.showinfo("Cancelled", "Dispensing interrupted. Hardware disabled and sequence halted.")
        self.controller.show_frame("HomeView")

    def complete_dispense(self):
        spice_backend.deactivate_hardware_slots()
        self.controller.save_config()
        self.status_title.config(text="Dispense Complete!")
        messagebox.showinfo("Success", "All spices dispensed sequentially!")
        self.controller.show_frame("HomeView")


# --- Dedicated Current Capacity View (Tabbed for 3 Levels x 8 Slots) ---
class CapacityView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=6, padx=5)
        create_nav_btn(side, "Tare Scales\n(Reset 100g)", self.on_tare, bg=ACCENT_COLOR).pack(fill="x", pady=6, padx=5)

        self.container = tk.Frame(self, bg=BG_COLOR)
        self.container.pack(side="right", fill="both", expand=True, padx=10, pady=8)

        top_bar = tk.Frame(self.container, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=2)
        tk.Label(top_bar, text="Canister Weights", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(top_bar, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.rack = tk.Frame(self.container, bg=BG_COLOR)
        self.rack.pack(fill="both", expand=True, pady=8)

    def on_show(self):
        self.switch_level(self.current_level)

    def switch_level(self, level):
        self.current_level = level
        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()

        for w in self.rack.winfo_children():
            w.destroy()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            name, data = self.controller.get_spice_at(self.current_level, loc)
            empty = is_empty_name(name)
            weight = 0.0 if empty else data["weight"]
            pct = 0.0 if empty else (weight / self.controller.max_capacity) * 100.0

            col = tk.Frame(self.rack, bg=CARD_COLOR, padx=3, pady=5)
            col.pack(side="left", fill="both", expand=True, padx=2)

            tk.Label(col, text=f"S{loc}", font=("Helvetica", 9, "bold"), bg=CARD_COLOR, fg=ACCENT_COLOR).pack()

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=42, height=170)
            canvas.pack(fill="both", expand=True, pady=4)

            bar_color = "#333333" if empty else (ALERT_COLOR if pct < 20 else SUCCESS_COLOR)
            h = 170
            fill_h = h * (pct / 100.0)
            canvas.create_rectangle(0, h - fill_h, 80, h, fill=bar_color, outline="")

            info_text = "0g" if empty else f"{weight:.0f}g\n({pct:.0f}%)"
            display_name = "EMPTY" if empty else name
            tk.Label(col, text=info_text, font=("Helvetica", 8), bg=CARD_COLOR, fg=TEXT_MUTED).pack()
            tk.Label(col, text=display_name, font=("Helvetica", 8, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=62).pack(side="bottom")

    def on_tare(self):
        self.controller.tare_scales()
        self.switch_level(self.current_level)
        messagebox.showinfo("Tare Complete", "Active canisters across all 3 levels reset to 100.0g.")


# --- Settings View ---
class SettingsView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Home", self.go_home).pack(fill="x", pady=6, padx=5)

        body = tk.Frame(self, bg=BG_COLOR)
        body.pack(side="right", fill="both", expand=True, padx=20, pady=12)

        tk.Label(body, text="Machine Diagnostics & Maintenance", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w", pady=4)

        grid = tk.Frame(body, bg=BG_COLOR)
        grid.pack(fill="both", expand=True, pady=6)

        tk.Button(grid, text="Re-run Setup Wizard\n(Configure 3 Levels x 8 Slots)", font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR,
                  command=lambda: controller.show_frame("InitialSetupView")).grid(row=0, column=0, padx=8, pady=6, sticky="nsew")

        tk.Button(grid, text="Tare Scales / Zero Load Cells\n(Reset Active to 100g)", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=self.handle_tare).grid(row=0, column=1, padx=8, pady=6, sticky="nsew")

        tk.Button(grid, text="Purge / Clean Motors", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=lambda: messagebox.showinfo("Cleaning Cycle", "Running 5-second pulse purge across active augers...")).grid(row=1, column=0, padx=8, pady=6, sticky="nsew")

        tk.Button(grid, text="System Info (Pi Diagnostics)", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=lambda: messagebox.showinfo(
                      "Diagnostics",
                      f"Config File: {spice_backend.CONFIG_FILE}\n"
                      f"Architecture: {NUM_LEVELS} Levels x {SLOTS_PER_LEVEL} Slots\n"
                      f"Canister MUX DT: GPIO {spice_backend.MUX_DT_PIN} | Main Cup DT: GPIO {spice_backend.BASE_DT_PIN}\n"
                      f"Shared SCK: GPIO {spice_backend.SCK_PIN} | Rumble: GPIO {spice_backend.RUMBLE}\n"
                      f"Hardware Connected: {spice_backend.HW_CONNECTED}"
                  )).grid(row=1, column=1, padx=8, pady=6, sticky="nsew")

        tk.Button(grid, text="Read & Calibrate Weight Sensors\n(Main Cup / Canister MUX)", font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR,
                  command=lambda: controller.show_frame("LoadCellDebugView")).grid(row=2, column=0, padx=8, pady=6, sticky="nsew")

        tk.Button(grid, text="Test Stepper Motor\n(Spin 1 Rev)", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=self.test_stepper_motor).grid(row=2, column=1, padx=8, pady=6, sticky="nsew")

        self.rumble_btn = tk.Button(
            grid,
            text="Rumble Motor (GPIO 21): OFF\n(Tap to Activate)",
            font=FONT_BTN,
            bg=CARD_COLOR,
            fg=TEXT_COLOR,
            command=self.toggle_rumble_motor
        )
        self.rumble_btn.grid(row=3, column=0, columnspan=2, padx=8, pady=6, sticky="nsew")

        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        for r in range(4):
            grid.grid_rowconfigure(r, weight=1)

    def on_show(self):
        self.update_rumble_btn_ui()

    def go_home(self):
        spice_backend.set_rumble(False)
        self.update_rumble_btn_ui()
        self.controller.show_frame("HomeView")

    def toggle_rumble_motor(self):
        spice_backend.toggle_rumble()
        self.update_rumble_btn_ui()

    def update_rumble_btn_ui(self):
        if spice_backend.RUMBLE_STATE:
            self.rumble_btn.config(
                text=f"Rumble Motor (GPIO {spice_backend.RUMBLE}): ON\n(Tap to Turn OFF)",
                bg=ACCENT_COLOR,
                fg="white"
            )
        else:
            self.rumble_btn.config(
                text=f"Rumble Motor (GPIO {spice_backend.RUMBLE}): OFF\n(Tap to Activate)",
                bg=CARD_COLOR,
                fg=TEXT_COLOR
            )

    def handle_tare(self):
        self.controller.tare_scales()
        messagebox.showinfo("Calibration", "Zero point calibrated. Active canisters reset to 100.0g.")

    def test_stepper_motor(self):
        messagebox.showinfo("Motor Test", "Spinning stepper motor for one revolution...")
        spice_backend.run_motor_test()


# --- Load Cell Debug, Multi-Sensor Reader & Two-Point Calibration View ---
class LoadCellDebugView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.update_job = None
        self.last_raw_val = 0

        # Sensor selection state: "BASE" (Main Cup) or "MUX" (Canister)
        self.sensor_mode = "BASE"
        self.selected_level = 1
        self.selected_slot = 1
        self.known_weight_var = tk.StringVar(value="64.1")

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Back", self.go_back).pack(fill="x", pady=6, padx=5)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=12, pady=6)

        # 1. Sensor Source Selector (Main Cup vs Canister MUX)
        mode_frame = tk.Frame(self.body, bg=CARD_COLOR, padx=6, pady=4)
        mode_frame.pack(fill="x", pady=2)

        tk.Label(mode_frame, text="Sensor:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_MUTED).pack(side="left", padx=4)

        self.base_btn = tk.Button(
            mode_frame,
            text=f"Main Cup (GPIO {spice_backend.BASE_DT_PIN})",
            font=FONT_BTN,
            relief="flat",
            padx=8,
            pady=3,
            command=lambda: self.set_sensor_mode("BASE")
        )
        self.base_btn.pack(side="left", expand=True, fill="x", padx=3)

        self.mux_btn = tk.Button(
            mode_frame,
            text=f"Canister MUX (GPIO {spice_backend.MUX_DT_PIN})",
            font=FONT_BTN,
            relief="flat",
            padx=8,
            pady=3,
            command=lambda: self.set_sensor_mode("MUX")
        )
        self.mux_btn.pack(side="left", expand=True, fill="x", padx=3)

        # 2. Canister Level & Slot Selector Frame
        self.mux_controls = tk.Frame(self.body, bg=CARD_COLOR, padx=6, pady=4)
        self.mux_controls.pack(fill="x", pady=2)

        lvl_row = tk.Frame(self.mux_controls, bg=CARD_COLOR)
        lvl_row.pack(fill="x", pady=1)
        tk.Label(lvl_row, text="Level:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_MUTED, width=6, anchor="w").pack(side="left")
        self.lvl_btns = {}
        for lvl in range(1, NUM_LEVELS + 1):
            b = tk.Button(
                lvl_row, text=f"Level {lvl}", font=FONT_BTN, relief="flat", width=9,
                command=lambda l=lvl: self.select_canister(l, self.selected_slot)
            )
            b.pack(side="left", padx=3, expand=True, fill="x")
            self.lvl_btns[lvl] = b

        slot_row = tk.Frame(self.mux_controls, bg=CARD_COLOR)
        slot_row.pack(fill="x", pady=1)
        tk.Label(slot_row, text="Slot:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_MUTED, width=6, anchor="w").pack(side="left")
        self.slot_btns = {}
        for loc in range(1, SLOTS_PER_LEVEL + 1):
            b = tk.Button(
                slot_row, text=f"S{loc}", font=FONT_BTN, relief="flat", width=4,
                command=lambda s=loc: self.select_canister(self.selected_level, s)
            )
            b.pack(side="left", padx=2, expand=True, fill="x")
            self.slot_btns[loc] = b

        # 3. Live Readout Display (Grams + Raw ADC)
        readout_card = tk.Frame(self.body, bg=CARD_COLOR, padx=10, pady=6)
        readout_card.pack(fill="x", pady=4)

        self.sensor_title_lbl = tk.Label(readout_card, text="", font=FONT_SUBHEADER, bg=CARD_COLOR, fg=TEXT_COLOR)
        self.sensor_title_lbl.pack(anchor="w")

        self.route_info_lbl = tk.Label(readout_card, text="", font=("Helvetica", 9), bg=CARD_COLOR, fg=TEXT_MUTED)
        self.route_info_lbl.pack(anchor="w", pady=(0, 4))

        vals_row = tk.Frame(readout_card, bg=CARD_COLOR)
        vals_row.pack(fill="x", pady=2)

        self.grams_lbl = tk.Label(vals_row, text="0.0 g", font=("Helvetica", 28, "bold"), bg=CARD_COLOR, fg=ACCENT_COLOR)
        self.grams_lbl.pack(side="left", padx=(0, 20))

        self.raw_lbl = tk.Label(
            vals_row,
            text="Raw ADC: 0\nZero Pt: 0 | Scale: 1.00 cts/g",
            font=FONT_BODY,
            bg=CARD_COLOR,
            fg=TEXT_MUTED,
            justify="left"
        )
        self.raw_lbl.pack(side="left")

        self.canvas = tk.Canvas(readout_card, bg="#262626", highlightthickness=0, width=560, height=22)
        self.canvas.pack(fill="x", pady=4)

        # 4. Guided Two-Point Calibration Controls (Zero Point + Known Weight Point)
        cal_card = tk.LabelFrame(
            self.body, text=" Two-Point Calibration (Zero Point + Known Weight) ",
            font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR, padx=8, pady=6
        )
        cal_card.pack(fill="x", pady=3)

        top_cal_row = tk.Frame(cal_card, bg=CARD_COLOR)
        top_cal_row.pack(fill="x", pady=2)

        tk.Label(top_cal_row, text="Known Weight (g):", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR).pack(side="left", padx=2)

        tk.Entry(
            top_cal_row, textvariable=self.known_weight_var, font=FONT_SUBHEADER,
            bg="#2A2A2A", fg="white", insertbackground="white", width=7
        ).pack(side="left", padx=3)

        tk.Button(
            top_cal_row, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=3,
            command=lambda: VirtualKeyboard(self, self.known_weight_var, "Enter Known Weight (g)")
        ).pack(side="left", padx=3)

        tk.Button(
            top_cal_row,
            text="Calibrate Sensor (Zero + Known Weight)",
            font=FONT_BTN,
            bg=ACCENT_COLOR,
            fg="white",
            activebackground=ACCENT_COLOR,
            relief="flat",
            padx=10,
            pady=5,
            command=self.run_two_point_calibration
        ).pack(side="left", padx=8, expand=True, fill="x")

        tk.Button(
            top_cal_row,
            text="Re-Zero Only",
            font=FONT_BTN,
            bg="#37474F",
            fg="white",
            activebackground=ACCENT_COLOR,
            relief="flat",
            padx=8,
            pady=5,
            command=self.tare_current_sensor
        ).pack(side="right", padx=2)

    def get_active_sensor_key(self):
        if self.sensor_mode == "BASE":
            return "BASE"
        return f"L{self.selected_level}_S{self.selected_slot}"

    def get_active_dt_pin(self):
        return (
            spice_backend.BASE_DT_PIN
            if self.sensor_mode == "BASE"
            else spice_backend.MUX_DT_PIN
        )

    def on_show(self):
        self.set_sensor_mode(self.sensor_mode)
        self.update_sensor()

    def set_sensor_mode(self, mode):
        self.sensor_mode = mode
        if mode == "BASE":
            spice_backend.deactivate_hardware_slots()
        else:
            spice_backend.select_hardware_slot(self.selected_level, self.selected_slot)
        self.refresh_controls_ui()

    def select_canister(self, level, slot):
        self.selected_level = level
        self.selected_slot = slot
        if self.sensor_mode != "MUX":
            self.sensor_mode = "MUX"
        spice_backend.select_hardware_slot(self.selected_level, self.selected_slot)
        self.refresh_controls_ui()

    def refresh_controls_ui(self):
        is_base = (self.sensor_mode == "BASE")
        self.base_btn.config(bg=ACCENT_COLOR if is_base else TAB_INACTIVE, fg="white")
        self.mux_btn.config(bg=ACCENT_COLOR if not is_base else TAB_INACTIVE, fg="white")

        for lvl, btn in self.lvl_btns.items():
            active = (not is_base and lvl == self.selected_level)
            btn.config(
                bg=ACCENT_COLOR if active else "#2A2A2A",
                fg="white" if not is_base else "#777"
            )

        for loc, btn in self.slot_btns.items():
            active = (not is_base and loc == self.selected_slot)
            btn.config(
                bg=ACCENT_COLOR if active else "#2A2A2A",
                fg="white" if not is_base else "#777"
            )

        if is_base:
            self.sensor_title_lbl.config(text="Reading: Main Cup Load Cell (BASE)")
            self.route_info_lbl.config(
                text=f"Data Pin: BASE_DT_PIN (GPIO {spice_backend.BASE_DT_PIN}) | Shared SCK: GPIO {spice_backend.SCK_PIN}"
            )
        else:
            spice_name, _ = self.controller.get_spice_at(self.selected_level, self.selected_slot)
            disp_name = "EMPTY" if is_empty_name(spice_name) else spice_name
            mux_bits = f"{self.selected_slot - 1:03b}"
            self.sensor_title_lbl.config(
                text=f"Reading: Canister Level {self.selected_level}, Slot {self.selected_slot} ({disp_name})"
            )
            self.route_info_lbl.config(
                text=f"Data Pin: MUX_DT_PIN (GPIO {spice_backend.MUX_DT_PIN}) | Token: Level {self.selected_level} | MUX: {mux_bits}"
            )

    def run_two_point_calibration(self):
        """
        Guided two-point calibration:
        1. Captures the Zero Point (empty sensor).
        2. Captures the Known Weight Point (sensor loaded with known_grams).
        3. Computes offset = zero_point and scale = (known_point - zero_point) / known_grams.
        """
        raw_str = self.known_weight_var.get().strip()
        try:
            known_grams = float(raw_str)
            if known_grams <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                "Invalid Weight",
                "Please enter a positive number for the known weight in grams (e.g., 64.1)."
            )
            return

        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()

        # Pause periodic UI polling while taking multi-sample calibration readings
        if self.update_job:
            self.after_cancel(self.update_job)
            self.update_job = None

        try:
            # --- POINT 1: ZERO POINT ---
            step1_ok = messagebox.askokcancel(
                "Step 1 of 2: Zero Point",
                f"Calibrating Sensor '{sensor_key}':\n\n"
                f"1. Remove all weight from '{sensor_key}' so it is completely empty.\n"
                f"2. Tap OK to record the Zero Point."
            )
            if not step1_ok:
                return

            zero_point = float(spice_backend.get_average(readings=5, dt_pin=dt_pin))

            # --- POINT 2: KNOWN WEIGHT POINT ---
            step2_ok = messagebox.askokcancel(
                "Step 2 of 2: Known Weight Point",
                f"Zero Point recorded ({zero_point:,.0f}).\n\n"
                f"1. Place the {known_grams:.1f}g reference weight onto '{sensor_key}'.\n"
                f"2. Wait 1 second for it to settle, then tap OK."
            )
            if not step2_ok:
                return

            known_point = float(spice_backend.get_average(readings=5, dt_pin=dt_pin))
            delta = known_point - zero_point

            if abs(delta) < 1e-3:
                messagebox.showwarning(
                    "Calibration Failed",
                    f"Zero Point ({zero_point:,.0f}) and Known Weight Point ({known_point:,.0f}) are identical!\n\n"
                    "No change in ADC reading was detected. Check wiring and hardware connection."
                )
                return

            scale_factor = delta / known_grams

            cal = self.controller.get_sensor_calibration(sensor_key)
            cal["offset"] = zero_point
            cal["scale"] = scale_factor

            # If calibrating a canister, optionally sync its stored spice weight
            if self.sensor_mode == "MUX":
                spice_name, _ = self.controller.get_spice_at(self.selected_level, self.selected_slot)
                if spice_name and not is_empty_name(spice_name):
                    self.controller.spices[spice_name]["weight"] = round(known_grams, 2)

            self.controller.save_config()

            messagebox.showinfo(
                "Two-Point Calibration Complete",
                f"Sensor '{sensor_key}' calibrated to grams!\n\n"
                f"• Zero Point (0.0g): {zero_point:,.0f}\n"
                f"• Known Point ({known_grams:.1f}g): {known_point:,.0f}\n"
                f"• Net Delta: {delta:,.0f} counts\n"
                f"• Scale Factor: {scale_factor:,.2f} counts/g"
            )
        finally:
            self.update_sensor()

    def tare_current_sensor(self):
        """Quickly updates only the zero point (offset) while keeping the existing scale factor."""
        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()
        raw_zero = float(spice_backend.get_average(readings=4, dt_pin=dt_pin))

        cal = self.controller.get_sensor_calibration(sensor_key)
        cal["offset"] = raw_zero
        self.controller.save_config()

        messagebox.showinfo(
            "Sensor Re-Zeroed",
            f"Sensor '{sensor_key}' Zero Point updated to: {raw_zero:,.0f}"
        )

    def go_back(self):
        if self.update_job:
            self.after_cancel(self.update_job)
            self.update_job = None
        spice_backend.deactivate_hardware_slots()
        self.controller.show_frame("SettingsView")

    def update_sensor(self):
        dt_pin = self.get_active_dt_pin()
        sensor_key = self.get_active_sensor_key()

        raw_val = spice_backend.get_average(readings=2, dt_pin=dt_pin)
        self.last_raw_val = raw_val

        cal = self.controller.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        scale = cal.get("scale", 1.0)
        grams = self.controller.raw_to_grams(raw_val, sensor_key)

        if abs(scale - 1.0) < 1e-6 and abs(offset) < 1e-6:
            self.grams_lbl.config(text=f"{grams:,.1f} g (Uncalibrated)")
        else:
            self.grams_lbl.config(text=f"{grams:,.1f} g")

        self.raw_lbl.config(
            text=f"Raw ADC: {int(raw_val):,}\nZero Pt: {offset:,.0f} | Scale: {scale:,.2f} cts/g"
        )

        pct = max(0.0, min(abs(grams) / self.controller.max_capacity, 1.0))
        self.canvas.delete("all")
        w = self.canvas.winfo_width() or 560
        h = 22
        fill_w = w * pct
        self.canvas.create_rectangle(0, 0, fill_w, h, fill=ACCENT_COLOR, outline="")

        self.update_job = self.after(200, self.update_sensor)


def on_closing_app():
    spice_backend.cleanup_gpio()
    app.destroy()


if __name__ == "__main__":
    app = SpiceApp()
    app.protocol("WM_DELETE_WINDOW", on_closing_app)
    app.mainloop()