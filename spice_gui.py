import os
import json
import tkinter as tk
from tkinter import messagebox
import time
import threading

# Import hardware backend & stepper motor control
import spice_backend
import stepperMotor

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
    "CHILI POWDER",
    "CUMIN",
    "GARLIC POWDER",
    "OREGANO",
    "BASIL",
    "BLACK PEPPER",
    "TURMERIC"
]

COMMON_SPICES = [
    "ALLSPICE",
    "BASIL",
    "BAY LEAVES",
    "BLACK PEPPER",
    "CAJUN SEASONING",
    "CARDAMOM",
    "CAYENNE PEPPER",
    "CELERY SEED",
    "CHILI POWDER",
    "CINNAMON",
    "CLOVES",
    "CORIANDER",
    "CRUSHED RED PEPPER",
    "CUMIN",
    "CURRY POWDER",
    "DILL WEED",
    "FENNEL SEED",
    "GARAM MASALA",
    "GARLIC POWDER",
    "GINGER",
    "HOLY VOODOO",
    "ITALIAN SEASONING",
    "LEMON PEPPER",
    "MARJORAM",
    "MUSTARD POWDER",
    "NUTMEG",
    "ONION POWDER",
    "OREGANO",
    "PAPRIKA",
    "PARSLEY",
    "ROSEMARY",
    "SAGE",
    "SEA SALT",
    "SMOKED PAPRIKA",
    "THYME",
    "TURMERIC",
    "WHITE PEPPER"
]

def is_empty_name(name):
    return not name or name.strip().upper().startswith("EMPTY")


def empty_key(level, location):
    return f"EMPTY_L{level}_S{location}"


def slot_sensor_key(level, location):
    return f"L{level}_S{location}"


class VirtualKeyboard(tk.Frame):
    def __init__(self, parent, target_var, title="Enter Text"):
        # Attach directly to the root Tk window so it overlays the 800x480 screen
        root = parent.winfo_toplevel()
        super().__init__(root, bg="#000000")
        self.parent = parent
        self.target_var = target_var

        # Pause background sensor polling on the active view while typing
        self.was_polling = False
        if hasattr(parent, "polling_active") and parent.polling_active:
            self.was_polling = True
            parent.polling_active = False

        # Cover the entire 800x480 window as a modal backdrop
        self.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.tkraise()

        # Top preview bar showing the title and live text being typed
        top_bar = tk.Frame(self, bg="#1A1A1A", padx=12, pady=10)
        top_bar.pack(fill="x", padx=10, pady=(15, 5))

        tk.Label(
            top_bar, text=f"{title}:", font=FONT_SUBHEADER, bg="#1A1A1A", fg=ACCENT_COLOR
        ).pack(side="left", padx=(0, 10))

        self.preview_lbl = tk.Label(
            top_bar, textvariable=self.target_var, font=FONT_HEADER,
            bg="#2A2A2A", fg="white", anchor="w", padx=10, pady=6, relief="sunken"
        )
        self.preview_lbl.pack(side="left", fill="x", expand=True, padx=5)

        tk.Button(
            top_bar, text="Clear", font=FONT_BTN, bg=ALERT_COLOR, fg="white",
            relief="flat", width=7, command=lambda: self.target_var.set("")
        ).pack(side="right", padx=5)

        # Keyboard container at the bottom half of the screen
        kb_frame = tk.Frame(self, bg=CARD_COLOR, bd=2, relief="ridge", padx=6, pady=6)
        kb_frame.pack(fill="both", expand=True, padx=10, pady=(5, 10))

        keys = [
            ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0', 'Back'],
            ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
            ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'],
            ['Z', 'X', 'C', 'V', 'B', 'N', 'M', 'Space', 'Done']
        ]

        for row in keys:
            f = tk.Frame(kb_frame, bg=CARD_COLOR)
            f.pack(expand=True, fill="both", padx=4, pady=2)
            for k in row:
                btn_width = 7 if k in ['Back', 'Space', 'Done'] else 4
                btn_bg = SUCCESS_COLOR if k == 'Done' else ("#455A64" if k in ['Back', 'Space'] else "#333333")
                tk.Button(
                    f, text=k, font=("Helvetica", 12, "bold"), bg=btn_bg, fg="white",
                    activebackground=ACCENT_COLOR, activeforeground="white",
                    relief="flat", width=btn_width,
                    command=lambda val=k: self.press(val)
                ).pack(side="left", expand=True, fill="both", padx=2)

    def press(self, key):
        cur = self.target_var.get()
        if key == 'Back':
            self.target_var.set(cur[:-1])
        elif key == 'Space':
            self.target_var.set(cur + " ")
        elif key == 'Done':
            self.close_kb()
        else:
            self.target_var.set(cur + key)

    def close_kb(self):
        # Resume sensor polling if it was active before opening the keyboard
        if self.was_polling:
            self.parent.polling_active = True
            if hasattr(self.parent, "_sensor_poll_worker"):
                threading.Thread(target=self.parent._sensor_poll_worker, daemon=True).start()
                self.parent.update_ui_from_latest()
            elif hasattr(self.parent, "_debug_poll_worker"):
                threading.Thread(target=self.parent._debug_poll_worker, daemon=True).start()
                self.parent.update_sensor_ui()

        self.place_forget()
        self.destroy()


class SpiceApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Automated Spice Rack")
        self.geometry("800x480")
        self.configure(bg=BG_COLOR)
        self.resizable(False, False)

        self.max_capacity = MAX_CAPACITY

        # Calibration dictionary keyed by sensor ID ("BASE" or "L{lvl}_S{loc}")
        # Format: {"offset": float, "scale": float, "calibrated": bool}
        self.calibrations = {}
        self.init_default_calibrations()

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
            self.refresh_all_canister_weights_async(
                on_complete=lambda: self.frames["HomeView"].on_show()
            )
        else:
            self.show_frame("InitialSetupView")

    def init_default_calibrations(self):
        self.calibrations["BASE"] = {"offset": 0.0, "scale": 1.0, "calibrated": False}
        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                self.calibrations[slot_sensor_key(lvl, loc)] = {
                    "offset": 0.0,
                    "scale": 1.0,
                    "calibrated": False
                }

    def get_sensor_calibration(self, sensor_key):
        if sensor_key not in self.calibrations:
            self.calibrations[sensor_key] = {"offset": 0.0, "scale": 1.0, "calibrated": False}
        return self.calibrations[sensor_key]

    def is_sensor_calibrated(self, sensor_key):
        cal = self.get_sensor_calibration(sensor_key)
        return bool(cal.get("calibrated", False)) and abs(cal.get("scale", 0.0)) > 1e-6

    def raw_to_grams(self, raw_val, sensor_key):
        """
        Converts raw ADC reading to grams using stored calibration.
        If the sensor is uncalibrated, returns 0.0g as required.
        """
        if not self.is_sensor_calibrated(sensor_key):
            return 0.0
        cal = self.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        scale = cal.get("scale", 1.0)
        grams = (raw_val - offset) / scale
        return max(0.0, round(grams, 2))

    def read_sensor_grams(self, level=None, location=None, is_base=False, readings=2, select_slot=True):
        """
        Reads hardware sensor and returns weight in grams.
        Returns 0.0 immediately if the sensor is uncalibrated.
        """
        if is_base:
            if not self.is_sensor_calibrated("BASE"):
                return 0.0
            raw = spice_backend.read_base_cup(readings=readings)
            return self.raw_to_grams(raw, "BASE")
        else:
            s_key = slot_sensor_key(level, location)
            if not self.is_sensor_calibrated(s_key):
                return 0.0
            raw = spice_backend.read_canister(
                level, location, readings=readings, select_slot=select_slot
            )
            return self.raw_to_grams(raw, s_key)

    def refresh_canister_weight(self, level, location):
        """
        Updates a single canister's weight from its load cell.
        If uncalibrated or marked EMPTY, weight is set to 0.0g.
        """
        name, data = self.get_spice_at(level, location)
        if not name or is_empty_name(name):
            if data is not None:
                data["weight"] = 0.0
            return 0.0

        s_key = slot_sensor_key(level, location)
        if not self.is_sensor_calibrated(s_key):
            data["weight"] = 0.0
            return 0.0

        if spice_backend.HW_CONNECTED:
            grams = self.read_sensor_grams(level=level, location=location, readings=2)
            data["weight"] = grams
        return data["weight"]

    def refresh_all_canister_weights(self):
        """Polls all active canister sensors (setting uncalibrated ones to 0.0g)."""
        for name, data in list(self.spices.items()):
            lvl = data["level"]
            loc = data["location"]
            s_key = slot_sensor_key(lvl, loc)
            if is_empty_name(name) or not self.is_sensor_calibrated(s_key):
                data["weight"] = 0.0
            elif spice_backend.HW_CONNECTED:
                data["weight"] = self.read_sensor_grams(level=lvl, location=loc, readings=2)
        spice_backend.deactivate_hardware_slots()

    def refresh_all_canister_weights_async(self, on_complete=None):
        """Polls all canister sensors in a background thread so the GUI stays responsive."""
        def _worker():
            self.refresh_all_canister_weights()
            if on_complete:
                self.after(0, on_complete)

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_level_weights_async(self, level, on_complete=None):
        """Polls only the 8 slots on a given level in a background thread."""
        def _worker():
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                self.refresh_canister_weight(level, loc)
            spice_backend.deactivate_hardware_slots()
            if on_complete:
                self.after(0, on_complete)

        threading.Thread(target=_worker, daemon=True).start()

    def init_default_spices(self):
        self.spices.clear()
        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                if lvl == 1 and loc <= len(DEFAULT_STARTER_SPICES):
                    spice_name = DEFAULT_STARTER_SPICES[loc - 1]
                    self.spices[spice_name] = {
                        "weight": 0.0,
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
        """Sets or overwrites the spice at (level, location), pulling weight from sensor if calibrated."""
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

        s_key = slot_sensor_key(level, location)
        if not self.is_sensor_calibrated(s_key):
            final_weight = 0.0
        elif weight is not None:
            final_weight = float(weight)
        elif spice_backend.HW_CONNECTED:
            final_weight = self.read_sensor_grams(level=level, location=location, readings=2)
        else:
            final_weight = 0.0

        self.spices[clean_name] = {
            "weight": final_weight,
            "level": int(level),
            "location": int(location)
        }
        return clean_name

    def move_spice(self, spice_name, target_level, target_location):
        """
        Swaps spice_name from its old (level, location) with whatever is at
        (target_level, target_location). If the target slot is EMPTY, the old
        location becomes EMPTY. If the target slot has an active spice, the two
        spices exchange coordinates and update their weights accordingly.
        """
        if spice_name not in self.spices:
            return False

        spice_data = self.spices[spice_name]
        old_level = int(spice_data["level"])
        old_location = int(spice_data["location"])
        src_weight = spice_data["weight"]

        target_level = int(target_level)
        target_location = int(target_location)

        if old_level == target_level and old_location == target_location:
            return True

        occupant_name, occupant_data = self.get_spice_at(target_level, target_location)
        occupant_is_empty = is_empty_name(occupant_name)
        occ_weight = occupant_data["weight"] if occupant_data else 0.0

        target_s_key = slot_sensor_key(target_level, target_location)
        old_s_key = slot_sensor_key(old_level, old_location)

        if occupant_is_empty:
            # Remove the empty placeholder at the target slot
            if occupant_name and occupant_name in self.spices:
                del self.spices[occupant_name]

            if self.is_sensor_calibrated(old_s_key) and not self.is_sensor_calibrated(target_s_key):
                self.calibrations[target_s_key] = dict(self.calibrations[old_s_key])

            new_src_weight = src_weight if self.is_sensor_calibrated(target_s_key) else 0.0
            if spice_backend.HW_CONNECTED and self.is_sensor_calibrated(target_s_key):
                new_src_weight = self.read_sensor_grams(level=target_level, location=target_location, readings=2)

            self.spices[spice_name] = {
                "weight": new_src_weight,
                "level": target_level,
                "location": target_location
            }

            self.spices[empty_key(old_level, old_location)] = {
                "weight": 0.0,
                "level": old_level,
                "location": old_location
            }
        else:
            # Swap the two active spices between (old_level, old_location) and (target_level, target_location)
            new_src_weight = src_weight if self.is_sensor_calibrated(target_s_key) else 0.0
            if spice_backend.HW_CONNECTED and self.is_sensor_calibrated(target_s_key):
                new_src_weight = self.read_sensor_grams(level=target_level, location=target_location, readings=2)

            new_occ_weight = occ_weight if self.is_sensor_calibrated(old_s_key) else 0.0
            if spice_backend.HW_CONNECTED and self.is_sensor_calibrated(old_s_key):
                new_occ_weight = self.read_sensor_grams(level=old_level, location=old_location, readings=2)

            self.spices[spice_name] = {
                "weight": new_src_weight,
                "level": target_level,
                "location": target_location
            }

            self.spices[occupant_name] = {
                "weight": new_occ_weight,
                "level": old_level,
                "location": old_location
            }

        self.save_config()
        return True

    def load_config(self):
        try:
            with open(spice_backend.CONFIG_FILE, "r") as f:
                data = json.load(f)

            if isinstance(data, dict) and "calibrations" in data and isinstance(data["calibrations"], dict):
                for k, v in data["calibrations"].items():
                    if isinstance(v, dict):
                        scale_val = float(v.get("scale", 1.0))
                        offset_val = float(v.get("offset", 0.0))
                        cal_flag = v.get("calibrated", (abs(scale_val - 1.0) > 1e-6 or abs(offset_val) > 1e-6))
                        self.calibrations[k] = {
                            "offset": offset_val,
                            "scale": scale_val,
                            "calibrated": bool(cal_flag)
                        }

            new_spices = {}
            if isinstance(data, dict) and "spices" in data and isinstance(data["spices"], list):
                for entry in data["spices"]:
                    name = entry.get("name", "EMPTY")
                    lvl = int(entry.get("level", 1))
                    loc = int(entry.get("location", 1))
                    s_key = slot_sensor_key(lvl, loc)
                    saved_w = float(entry.get("weight", 0.0))
                    weight = 0.0 if (is_empty_name(name) or not self.is_sensor_calibrated(s_key)) else saved_w
                    key = empty_key(lvl, loc) if is_empty_name(name) else name
                    new_spices[key] = {"weight": weight, "level": lvl, "location": loc}

                if "seasonings" in data and isinstance(data["seasonings"], dict):
                    self.seasonings = data["seasonings"]
            else:
                for slot_str, name in data.items():
                    slot_id = int(slot_str)
                    lvl = ((slot_id - 1) // SLOTS_PER_LEVEL) + 1
                    loc = ((slot_id - 1) % SLOTS_PER_LEVEL) + 1
                    key = empty_key(lvl, loc) if is_empty_name(name) else name
                    new_spices[key] = {"weight": 0.0, "level": lvl, "location": loc}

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
                s_key = slot_sensor_key(info["level"], info["location"])
                w = 0.0 if (saved_name == "EMPTY" or not self.is_sensor_calibrated(s_key)) else round(info["weight"], 2)
                spice_list.append({
                    "name": saved_name,
                    "level": info["level"],
                    "location": info["location"],
                    "weight": w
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
            if not is_empty_name(name):
                s_key = slot_sensor_key(s["level"], s["location"])
                if not self.is_sensor_calibrated(s_key):
                    lows.append(f"{name} (Uncalibrated: 0.0g)")
                elif (s["weight"] / self.max_capacity) < 0.2:
                    lows.append(f"{name} ({s['weight']:.1f}g left)")
        return lows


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


class InitialSetupView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.wizard_mode = "BASE"
        self.current_level = 1
        self.current_slot = 1
        self.poll_job = None
        self.polling_active = False
        self.latest_raw_val = 0.0
        self.action_busy = False
        self.route_dirty = True

        self.spice_name_var = tk.StringVar(value="")
        self.common_spice_var = tk.StringVar(value="Common Spices ▼")
        self.known_weight_var = tk.StringVar(value="64")

        # Top Header & Mode/Level Selector
        header = tk.Frame(self, bg=BG_COLOR)
        header.pack(fill="x", padx=12, pady=4)
        tk.Label(header, text="Setup & Calibration Wizard", font=FONT_HEADER, bg=BG_COLOR, fg=ACCENT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(header, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        # Slot Bar (S1..S8) for quick jumping when in Canister mode
        self.slot_bar = tk.Frame(self, bg=CARD_COLOR, padx=6, pady=4)
        self.slot_bar.pack(fill="x", padx=12, pady=2)
        self.slot_bar_lbl = tk.Label(self.slot_bar, text="Slot:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_MUTED, width=5, anchor="w")
        self.slot_bar_lbl.pack(side="left")
        self.slot_btns = {}
        for s in range(1, SLOTS_PER_LEVEL + 1):
            b = tk.Button(
                self.slot_bar, text=f"S{s}", font=FONT_BTN, relief="flat", width=5,
                command=lambda loc=s: self.select_canister_slot(self.current_level, loc)
            )
            b.pack(side="left", padx=2, expand=True, fill="x")
            self.slot_btns[s] = b

        # Main Wizard Card
        self.card = tk.Frame(self, bg=CARD_COLOR, padx=14, pady=8)
        self.card.pack(fill="both", expand=True, padx=12, pady=4)

        self.slot_title_lbl = tk.Label(self.card, text="", font=FONT_SUBHEADER, bg=CARD_COLOR, fg=TEXT_COLOR)
        self.slot_title_lbl.pack(anchor="w", pady=(0, 4))

        # Step A: Spice Name, Common Spices Dropdown, or Mark Empty
        self.name_row = tk.Frame(self.card, bg=CARD_COLOR)
        self.name_row.pack(fill="x", pady=4)

        self.name_lbl = tk.Label(self.name_row, text="Spice Name:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, width=11, anchor="w")
        self.name_lbl.pack(side="left")
        self.name_entry = tk.Entry(self.name_row, textvariable=self.spice_name_var, font=FONT_SUBHEADER, bg="#2A2A2A", fg="white",
                                   insertbackground="white", width=14)
        self.name_entry.pack(side="left", padx=4, fill="x", expand=True)

        self.common_dropdown = tk.OptionMenu(
            self.name_row, self.common_spice_var, *COMMON_SPICES,
            command=self.on_common_spice_selected
        )
        self.common_dropdown.config(
            font=FONT_BTN, bg="#333333", fg="white",
            activebackground=ACCENT_COLOR, activeforeground="white",
            highlightthickness=0, relief="flat", width=15
        )
        self.common_dropdown["menu"].config(
            font=FONT_BODY, bg="#2A2A2A", fg="white",
            activebackground=ACCENT_COLOR, activeforeground="white"
        )
        self.common_dropdown.pack(side="left", padx=3)

        self.kb_name_btn = tk.Button(self.name_row, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=4,
                                     command=lambda: VirtualKeyboard(self, self.spice_name_var, "Enter Spice Name"))
        self.kb_name_btn.pack(side="left", padx=3)
        self.empty_btn = tk.Button(self.name_row, text="EMPTY (Skip)", font=FONT_BTN, bg="#37474F", fg="#FF8A80", relief="flat", padx=8,
                                   command=self.mark_slot_empty_and_next)
        self.empty_btn.pack(side="left", padx=4)

        # Step B: Live Sensor Readout & Calibration
        self.sensor_box = tk.LabelFrame(self.card, text=" Load Cell Calibration ", font=FONT_BTN,
                                        bg=CARD_COLOR, fg=ACCENT_COLOR, padx=10, pady=6)
        self.sensor_box.pack(fill="both", expand=True, pady=4)

        live_row = tk.Frame(self.sensor_box, bg=CARD_COLOR)
        live_row.pack(fill="x", pady=2)
        self.live_grams_lbl = tk.Label(live_row, text="0.0 g (Uncalibrated)", font=("Helvetica", 20, "bold"),
                                       bg=CARD_COLOR, fg=ACCENT_COLOR)
        self.live_grams_lbl.pack(side="left", padx=(0, 15))
        self.live_raw_lbl = tk.Label(live_row, text="Raw ADC: 0 | Offset: 0 | Scale: 1.00", font=FONT_BODY,
                                     bg=CARD_COLOR, fg=TEXT_MUTED)
        self.live_raw_lbl.pack(side="left")

        cal_actions = tk.Frame(self.sensor_box, bg=CARD_COLOR)
        cal_actions.pack(fill="x", pady=6)

        self.zero_btn = tk.Button(cal_actions, text="1. Zero / Tare Empty", font=FONT_BTN, bg="#37474F", fg="white",
                                  relief="flat", padx=10, pady=6, command=self.zero_current_sensor)
        self.zero_btn.pack(side="left", padx=(0, 10))

        tk.Label(cal_actions, text="Weight (nearest whole g):", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR).pack(side="left", padx=2)
        tk.Entry(cal_actions, textvariable=self.known_weight_var, font=FONT_SUBHEADER, bg="#2A2A2A", fg="white",
                 insertbackground="white", width=6).pack(side="left", padx=3)
        tk.Button(cal_actions, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=3,
                  command=lambda: VirtualKeyboard(self, self.known_weight_var, "Enter Weight (Nearest Whole Gram)")).pack(side="left", padx=3)

        self.cal_btn = tk.Button(cal_actions, text="2. Calibrate Weight", font=FONT_BTN, bg=ACCENT_COLOR, fg="white",
                                 relief="flat", padx=10, pady=6, command=self.calibrate_current_sensor)
        self.cal_btn.pack(side="right", padx=2)

        # Bottom Navigation Bar
        bottom = tk.Frame(self, bg=BG_COLOR)
        bottom.pack(fill="x", padx=12, pady=6)

        self.prev_btn = tk.Button(bottom, text="<- Prev", font=FONT_BTN, bg="#2A2A2A", fg="white", relief="flat",
                                  width=11, height=2, command=self.prev_step)
        self.prev_btn.pack(side="left", padx=4)

        self.next_btn = tk.Button(bottom, text="Save & Next ->", font=FONT_BTN, bg="#2E7D32", fg="white", relief="flat",
                                  width=18, height=2, command=self.save_and_next_step)
        self.next_btn.pack(side="left", padx=4)

        tk.Button(bottom, text="FINISH SETUP & START", font=FONT_BTN, bg=ACCENT_COLOR, fg="white", relief="flat",
                  height=2, command=self.finish_wizard).pack(side="right", fill="x", expand=True, padx=4)

    def on_common_spice_selected(self, selected_spice):
        self.spice_name_var.set(selected_spice)
        self.common_spice_var.set("Common Spices ▼")

    def on_show(self):
        self.select_main_cup()
        if not self.polling_active:
            self.polling_active = True
            threading.Thread(target=self._sensor_poll_worker, daemon=True).start()
        self.update_ui_from_latest()

    def stop_polling(self):
        self.polling_active = False
        if self.poll_job:
            self.after_cancel(self.poll_job)
            self.poll_job = None

    def _apply_hardware_route_if_needed(self):
        """Ensures the flip-flop token and MUX lines are latched before polling MUX_DT_PIN."""
        if self.route_dirty:
            self.route_dirty = False
            if self.wizard_mode == "BASE":
                spice_backend.deactivate_hardware_slots()
            else:
                spice_backend.select_hardware_slot(self.current_level, self.current_slot)
                time.sleep(0.05)

    def _sensor_poll_worker(self):
        """Background thread that continuously routes and reads the active HX711 without blocking Tkinter."""
        while self.polling_active:
            if not self.action_busy:
                self._apply_hardware_route_if_needed()
                _, dt_pin = self.get_active_wizard_sensor()
                self.latest_raw_val = spice_backend.get_average(readings=2, dt_pin=dt_pin)
            time.sleep(0.12)

    def _build_top_tabs(self):
        for w in self.tab_holder.winfo_children():
            w.destroy()

        bar = tk.Frame(self.tab_holder, bg=BG_COLOR)
        bar.pack()

        is_base = (self.wizard_mode == "BASE")
        base_cal_ok = self.controller.is_sensor_calibrated("BASE")
        base_bg = ACCENT_COLOR if is_base else (SUCCESS_COLOR if base_cal_ok else TAB_INACTIVE)

        tk.Button(
            bar, text="Main Cup", font=FONT_BTN, bg=base_bg, fg="white",
            activebackground=ACCENT_COLOR, relief="flat", width=9, pady=4,
            command=self.select_main_cup
        ).pack(side="left", padx=3)

        for lvl in range(1, NUM_LEVELS + 1):
            is_active = (self.wizard_mode == "CANISTER" and self.current_level == lvl)
            btn = tk.Button(
                bar, text=f"Level {lvl}", font=FONT_BTN,
                bg=ACCENT_COLOR if is_active else TAB_INACTIVE,
                fg="white", activebackground=ACCENT_COLOR, relief="flat", width=8, pady=4,
                command=lambda l=lvl: self.select_canister_slot(l, 1)
            )
            btn.pack(side="left", padx=3)

    def select_main_cup(self):
        if self.wizard_mode == "CANISTER":
            self.save_current_slot_state()
        self.wizard_mode = "BASE"
        self.route_dirty = True
        self._build_top_tabs()

        for s, btn in self.slot_btns.items():
            btn.config(bg="#222222", fg="#777")

        is_cal = self.controller.is_sensor_calibrated("BASE")
        cal_status = "CALIBRATED" if is_cal else "UNCALIBRATED (Assumed 0.0g)"
        self.slot_title_lbl.config(
            text=f"Step 0: Main Dispensing Cup (BASE GPIO {spice_backend.BASE_DT_PIN})  —  {cal_status}"
        )
        self.sensor_box.config(text=" Main Cup Load Cell Calibration (BASE_DT_PIN) ")

        self.spice_name_var.set("MAIN DISPENSING CUP")
        self.common_spice_var.set("Common Spices ▼")
        self.name_entry.config(state="disabled")
        self.common_dropdown.config(state="disabled")
        self.kb_name_btn.config(state="disabled")
        self.empty_btn.config(text="Skip Main Cup ->", command=lambda: self.select_canister_slot(1, 1))
        self.next_btn.config(text="Next: Level 1 Slot 1 ->")

    def select_canister_slot(self, level, slot):
        self.wizard_mode = "CANISTER"
        self.current_level = level
        self.current_slot = slot
        self.route_dirty = True
        self._build_top_tabs()

        self.name_entry.config(state="normal")
        self.common_dropdown.config(state="normal")
        self.common_spice_var.set("Common Spices ▼")
        self.kb_name_btn.config(state="normal")
        self.empty_btn.config(text="EMPTY (Skip Slot)", command=self.mark_slot_empty_and_next)
        self.next_btn.config(text="Save Slot & Next ->")
        self.sensor_box.config(text=f" Canister Load Cell Calibration (Level {level}, Slot {slot}) ")

        for s, btn in self.slot_btns.items():
            s_key = slot_sensor_key(self.current_level, s)
            is_cal = self.controller.is_sensor_calibrated(s_key)
            name, _ = self.controller.get_spice_at(self.current_level, s)
            if s == self.current_slot:
                bg = ACCENT_COLOR
            elif not is_empty_name(name) and is_cal:
                bg = SUCCESS_COLOR
            else:
                bg = "#2A2A2A"
            btn.config(bg=bg, fg="white")

        name, _ = self.controller.get_spice_at(level, slot)
        disp = "" if is_empty_name(name) else name
        self.spice_name_var.set(disp)

        s_key = slot_sensor_key(level, slot)
        cal_status = "CALIBRATED" if self.controller.is_sensor_calibrated(s_key) else "UNCALIBRATED (Assumed 0.0g)"
        self.slot_title_lbl.config(
            text=f"Configuring Level {level}, Slot {slot}  —  Sensor Status: {cal_status}"
        )

    def get_active_wizard_sensor(self):
        if self.wizard_mode == "BASE":
            return "BASE", spice_backend.BASE_DT_PIN
        return slot_sensor_key(self.current_level, self.current_slot), spice_backend.MUX_DT_PIN

    def save_current_slot_state(self):
        if self.wizard_mode == "BASE":
            self.controller.save_config()
            return

        raw_name = self.spice_name_var.get().strip()
        lvl, loc = self.current_level, self.current_slot
        s_key = slot_sensor_key(lvl, loc)

        if is_empty_name(raw_name):
            self.controller.set_spice_at(lvl, loc, "EMPTY", weight=0.0)
        else:
            if self.controller.is_sensor_calibrated(s_key):
                w = self.controller.raw_to_grams(self.latest_raw_val, s_key)
            else:
                w = 0.0
            self.controller.set_spice_at(lvl, loc, raw_name, weight=w)
        self.controller.save_config()

    def mark_slot_empty_and_next(self):
        if self.wizard_mode == "BASE":
            self.select_canister_slot(1, 1)
            return
        self.spice_name_var.set("EMPTY")
        self.controller.set_spice_at(self.current_level, self.current_slot, "EMPTY", weight=0.0)
        self.controller.save_config()
        self.advance_coordinates(1)

    def save_and_next_step(self):
        if self.wizard_mode == "BASE":
            self.controller.save_config()
            self.select_canister_slot(1, 1)
            return
        if not self.spice_name_var.get().strip():
            self.spice_name_var.set("EMPTY")
        self.save_current_slot_state()
        self.advance_coordinates(1)

    def prev_step(self):
        if self.wizard_mode == "BASE":
            return
        self.save_current_slot_state()
        if self.current_level == 1 and self.current_slot == 1:
            self.select_main_cup()
        else:
            self.advance_coordinates(-1)

    def advance_coordinates(self, step):
        idx = (self.current_level - 1) * SLOTS_PER_LEVEL + (self.current_slot - 1) + step
        total = NUM_LEVELS * SLOTS_PER_LEVEL
        idx = max(0, min(total - 1, idx))
        new_lvl = (idx // SLOTS_PER_LEVEL) + 1
        new_slot = (idx % SLOTS_PER_LEVEL) + 1
        self.select_canister_slot(new_lvl, new_slot)

    def zero_current_sensor(self):
        if self.action_busy:
            return
        self.action_busy = True
        self.zero_btn.config(state="disabled", text="Zeroing...")
        s_key, dt_pin = self.get_active_wizard_sensor()

        def _worker():
            if self.wizard_mode == "CANISTER":
                spice_backend.select_hardware_slot(self.current_level, self.current_slot)
                time.sleep(0.05)
            raw_zero = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.latest_raw_val = raw_zero
            self.after(0, lambda: self._finish_zero(s_key, raw_zero))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_zero(self, s_key, raw_zero):
        self.action_busy = False
        self.zero_btn.config(state="normal", text="1. Zero / Tare Empty")
        cal = self.controller.get_sensor_calibration(s_key)
        cal["offset"] = float(raw_zero)
        self.controller.save_config()
        label = "Main Cup (BASE)" if s_key == "BASE" else f"Level {self.current_level} Slot {self.current_slot}"
        messagebox.showinfo("Zeroed", f"{label} zero offset saved ({raw_zero:,.0f}).\nNow place known weight and tap '2. Calibrate Weight'.")

    def calibrate_current_sensor(self):
        if self.action_busy:
            return
        try:
            known_g = float(int(round(float(self.known_weight_var.get().strip()))))
            if known_g <= 0:
                raise ValueError
            self.known_weight_var.set(str(int(known_g)))
        except ValueError:
            messagebox.showwarning("Invalid Weight", "Enter a positive weight to the nearest whole gram (e.g., 64).")
            return

        self.action_busy = True
        self.cal_btn.config(state="disabled", text="Calibrating...")
        s_key, dt_pin = self.get_active_wizard_sensor()

        def _worker():
            if self.wizard_mode == "CANISTER":
                spice_backend.select_hardware_slot(self.current_level, self.current_slot)
                time.sleep(0.05)
            raw_loaded = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.latest_raw_val = raw_loaded
            self.after(0, lambda: self._finish_calibrate(s_key, known_g, raw_loaded))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_calibrate(self, s_key, known_g, raw_loaded):
        self.action_busy = False
        self.cal_btn.config(state="normal", text="2. Calibrate Weight")
        cal = self.controller.get_sensor_calibration(s_key)
        offset = cal.get("offset", 0.0)
        delta = raw_loaded - offset

        if abs(delta) < 1e-3:
            if not spice_backend.HW_CONNECTED:
                cal["scale"] = 100.0
                cal["calibrated"] = True
                if self.wizard_mode == "CANISTER":
                    name = self.spice_name_var.get().strip()
                    if not is_empty_name(name):
                        self.controller.set_spice_at(self.current_level, self.current_slot, name, weight=known_g)
                    self.select_canister_slot(self.current_level, self.current_slot)
                else:
                    self.select_main_cup()
                self.controller.save_config()
                messagebox.showinfo("Simulated Calibration", f"[Simulation Mode] Calibrated {s_key} to {int(known_g)}g.")
                return

            messagebox.showwarning(
                "No Sensor Change",
                f"Loaded reading ({raw_loaded:,.0f}) matches zero offset ({offset:,.0f}).\n"
                "Zero the empty sensor first, then place the known weight on it."
            )
            return

        cal["scale"] = float(delta / known_g)
        cal["calibrated"] = True

        if self.wizard_mode == "CANISTER":
            name = self.spice_name_var.get().strip()
            if not is_empty_name(name):
                self.controller.set_spice_at(self.current_level, self.current_slot, name, weight=known_g)
            self.select_canister_slot(self.current_level, self.current_slot)
        else:
            self.select_main_cup()

        self.controller.save_config()
        messagebox.showinfo("Calibrated", f"Sensor '{s_key}' calibrated to {int(known_g)}g!")

    def update_ui_from_latest(self):
        if not self.polling_active:
            return
        s_key, _ = self.get_active_wizard_sensor()
        raw_val = self.latest_raw_val
        cal = self.controller.get_sensor_calibration(s_key)
        is_cal = self.controller.is_sensor_calibrated(s_key)
        grams = self.controller.raw_to_grams(raw_val, s_key)

        if is_cal:
            self.live_grams_lbl.config(text=f"{grams:.1f} g (Calibrated)", fg=SUCCESS_COLOR)
        else:
            self.live_grams_lbl.config(text="0.0 g (Uncalibrated -> Assumed 0g)", fg=ACCENT_COLOR)

        self.live_raw_lbl.config(
            text=f"Raw ADC: {int(raw_val):,} | Offset: {cal['offset']:,.0f} | Scale: {cal['scale']:,.2f}"
        )
        self.poll_job = self.after(150, self.update_ui_from_latest)

    def finish_wizard(self):
        self.save_current_slot_state()
        self.stop_polling()
        self.controller.show_frame("HomeView")
        self.controller.refresh_all_canister_weights_async(
            on_complete=lambda: (
                self.controller.save_config(),
                self.controller.frames["HomeView"].on_show()
            )
        )
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.wizard_mode = "BASE"
        self.current_level = 1
        self.current_slot = 1
        self.poll_job = None
        self.polling_active = False
        self.latest_raw_val = 0.0
        self.action_busy = False
        self.route_dirty = True

        self.spice_name_var = tk.StringVar(value="")
        self.known_weight_var = tk.StringVar(value="64")

        # Top Header & Mode/Level Selector
        header = tk.Frame(self, bg=BG_COLOR)
        header.pack(fill="x", padx=12, pady=4)
        tk.Label(header, text="Setup & Calibration Wizard", font=FONT_HEADER, bg=BG_COLOR, fg=ACCENT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(header, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        # Slot Bar (S1..S8) for quick jumping when in Canister mode
        self.slot_bar = tk.Frame(self, bg=CARD_COLOR, padx=6, pady=4)
        self.slot_bar.pack(fill="x", padx=12, pady=2)
        self.slot_bar_lbl = tk.Label(self.slot_bar, text="Slot:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_MUTED, width=5, anchor="w")
        self.slot_bar_lbl.pack(side="left")
        self.slot_btns = {}
        for s in range(1, SLOTS_PER_LEVEL + 1):
            b = tk.Button(
                self.slot_bar, text=f"S{s}", font=FONT_BTN, relief="flat", width=5,
                command=lambda loc=s: self.select_canister_slot(self.current_level, loc)
            )
            b.pack(side="left", padx=2, expand=True, fill="x")
            self.slot_btns[s] = b

        # Main Wizard Card
        self.card = tk.Frame(self, bg=CARD_COLOR, padx=14, pady=8)
        self.card.pack(fill="both", expand=True, padx=12, pady=4)

        self.slot_title_lbl = tk.Label(self.card, text="", font=FONT_SUBHEADER, bg=CARD_COLOR, fg=TEXT_COLOR)
        self.slot_title_lbl.pack(anchor="w", pady=(0, 4))

        # Step A: Spice Name or Mark Empty
        self.name_row = tk.Frame(self.card, bg=CARD_COLOR)
        self.name_row.pack(fill="x", pady=4)

        self.name_lbl = tk.Label(self.name_row, text="Spice Name:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, width=11, anchor="w")
        self.name_lbl.pack(side="left")
        self.name_entry = tk.Entry(self.name_row, textvariable=self.spice_name_var, font=FONT_SUBHEADER, bg="#2A2A2A", fg="white",
                                   insertbackground="white", width=18)
        self.name_entry.pack(side="left", padx=4, fill="x", expand=True)
        self.kb_name_btn = tk.Button(self.name_row, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=4,
                                     command=lambda: VirtualKeyboard(self, self.spice_name_var, "Enter Spice Name"))
        self.kb_name_btn.pack(side="left", padx=3)
        self.empty_btn = tk.Button(self.name_row, text="EMPTY (Skip)", font=FONT_BTN, bg="#37474F", fg="#FF8A80", relief="flat", padx=8,
                                   command=self.mark_slot_empty_and_next)
        self.empty_btn.pack(side="left", padx=4)

        # Step B: Live Sensor Readout & Calibration
        self.sensor_box = tk.LabelFrame(self.card, text=" Load Cell Calibration ", font=FONT_BTN,
                                        bg=CARD_COLOR, fg=ACCENT_COLOR, padx=10, pady=6)
        self.sensor_box.pack(fill="both", expand=True, pady=4)

        live_row = tk.Frame(self.sensor_box, bg=CARD_COLOR)
        live_row.pack(fill="x", pady=2)
        self.live_grams_lbl = tk.Label(live_row, text="0.0 g (Uncalibrated)", font=("Helvetica", 20, "bold"),
                                       bg=CARD_COLOR, fg=ACCENT_COLOR)
        self.live_grams_lbl.pack(side="left", padx=(0, 15))
        self.live_raw_lbl = tk.Label(live_row, text="Raw ADC: 0 | Offset: 0 | Scale: 1.00", font=FONT_BODY,
                                     bg=CARD_COLOR, fg=TEXT_MUTED)
        self.live_raw_lbl.pack(side="left")

        cal_actions = tk.Frame(self.sensor_box, bg=CARD_COLOR)
        cal_actions.pack(fill="x", pady=6)

        self.zero_btn = tk.Button(cal_actions, text="1. Zero / Tare Empty", font=FONT_BTN, bg="#37474F", fg="white",
                                  relief="flat", padx=10, pady=6, command=self.zero_current_sensor)
        self.zero_btn.pack(side="left", padx=(0, 10))

        tk.Label(cal_actions, text="Weight (nearest whole g):", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR).pack(side="left", padx=2)
        tk.Entry(cal_actions, textvariable=self.known_weight_var, font=FONT_SUBHEADER, bg="#2A2A2A", fg="white",
                 insertbackground="white", width=6).pack(side="left", padx=3)
        tk.Button(cal_actions, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=3,
                  command=lambda: VirtualKeyboard(self, self.known_weight_var, "Enter Weight (Nearest Whole Gram)")).pack(side="left", padx=3)

        self.cal_btn = tk.Button(cal_actions, text="2. Calibrate Weight", font=FONT_BTN, bg=ACCENT_COLOR, fg="white",
                                 relief="flat", padx=10, pady=6, command=self.calibrate_current_sensor)
        self.cal_btn.pack(side="right", padx=2)

        # Bottom Navigation Bar
        bottom = tk.Frame(self, bg=BG_COLOR)
        bottom.pack(fill="x", padx=12, pady=6)

        self.prev_btn = tk.Button(bottom, text="<- Prev", font=FONT_BTN, bg="#2A2A2A", fg="white", relief="flat",
                                  width=11, height=2, command=self.prev_step)
        self.prev_btn.pack(side="left", padx=4)

        self.next_btn = tk.Button(bottom, text="Save & Next ->", font=FONT_BTN, bg="#2E7D32", fg="white", relief="flat",
                                  width=18, height=2, command=self.save_and_next_step)
        self.next_btn.pack(side="left", padx=4)

        tk.Button(bottom, text="FINISH SETUP & START", font=FONT_BTN, bg=ACCENT_COLOR, fg="white", relief="flat",
                  height=2, command=self.finish_wizard).pack(side="right", fill="x", expand=True, padx=4)

    def on_show(self):
        self.select_main_cup()
        if not self.polling_active:
            self.polling_active = True
            threading.Thread(target=self._sensor_poll_worker, daemon=True).start()
        self.update_ui_from_latest()

    def stop_polling(self):
        self.polling_active = False
        if self.poll_job:
            self.after_cancel(self.poll_job)
            self.poll_job = None

    def _apply_hardware_route_if_needed(self):
        """Ensures the flip-flop token and MUX lines are latched before polling MUX_DT_PIN."""
        if self.route_dirty:
            self.route_dirty = False
            if self.wizard_mode == "BASE":
                spice_backend.deactivate_hardware_slots()
            else:
                spice_backend.select_hardware_slot(self.current_level, self.current_slot)
                time.sleep(0.05)

    def _sensor_poll_worker(self):
        """Background thread that continuously routes and reads the active HX711 without blocking Tkinter."""
        while self.polling_active:
            if not self.action_busy:
                self._apply_hardware_route_if_needed()
                _, dt_pin = self.get_active_wizard_sensor()
                self.latest_raw_val = spice_backend.get_average(readings=2, dt_pin=dt_pin)
            time.sleep(0.12)

    def _build_top_tabs(self):
        for w in self.tab_holder.winfo_children():
            w.destroy()

        bar = tk.Frame(self.tab_holder, bg=BG_COLOR)
        bar.pack()

        is_base = (self.wizard_mode == "BASE")
        base_cal_ok = self.controller.is_sensor_calibrated("BASE")
        base_bg = ACCENT_COLOR if is_base else (SUCCESS_COLOR if base_cal_ok else TAB_INACTIVE)

        tk.Button(
            bar, text="Main Cup", font=FONT_BTN, bg=base_bg, fg="white",
            activebackground=ACCENT_COLOR, relief="flat", width=9, pady=4,
            command=self.select_main_cup
        ).pack(side="left", padx=3)

        for lvl in range(1, NUM_LEVELS + 1):
            is_active = (self.wizard_mode == "CANISTER" and self.current_level == lvl)
            btn = tk.Button(
                bar, text=f"Level {lvl}", font=FONT_BTN,
                bg=ACCENT_COLOR if is_active else TAB_INACTIVE,
                fg="white", activebackground=ACCENT_COLOR, relief="flat", width=8, pady=4,
                command=lambda l=lvl: self.select_canister_slot(l, 1)
            )
            btn.pack(side="left", padx=3)

    def select_main_cup(self):
        if self.wizard_mode == "CANISTER":
            self.save_current_slot_state()
        self.wizard_mode = "BASE"
        self.route_dirty = True
        self._build_top_tabs()

        for s, btn in self.slot_btns.items():
            btn.config(bg="#222222", fg="#777")

        is_cal = self.controller.is_sensor_calibrated("BASE")
        cal_status = "CALIBRATED" if is_cal else "UNCALIBRATED (Assumed 0.0g)"
        self.slot_title_lbl.config(
            text=f"Step 0: Main Dispensing Cup (BASE GPIO {spice_backend.BASE_DT_PIN})  —  {cal_status}"
        )
        self.sensor_box.config(text=" Main Cup Load Cell Calibration (BASE_DT_PIN) ")

        self.spice_name_var.set("MAIN DISPENSING CUP")
        self.name_entry.config(state="disabled")
        self.kb_name_btn.config(state="disabled")
        self.empty_btn.config(text="Skip Main Cup ->", command=lambda: self.select_canister_slot(1, 1))
        self.next_btn.config(text="Next: Level 1 Slot 1 ->")

    def select_canister_slot(self, level, slot):
        self.wizard_mode = "CANISTER"
        self.current_level = level
        self.current_slot = slot
        self.route_dirty = True
        self._build_top_tabs()

        self.name_entry.config(state="normal")
        self.kb_name_btn.config(state="normal")
        self.empty_btn.config(text="EMPTY (Skip Slot)", command=self.mark_slot_empty_and_next)
        self.next_btn.config(text="Save Slot & Next ->")
        self.sensor_box.config(text=f" Canister Load Cell Calibration (Level {level}, Slot {slot}) ")

        for s, btn in self.slot_btns.items():
            s_key = slot_sensor_key(self.current_level, s)
            is_cal = self.controller.is_sensor_calibrated(s_key)
            name, _ = self.controller.get_spice_at(self.current_level, s)
            if s == self.current_slot:
                bg = ACCENT_COLOR
            elif not is_empty_name(name) and is_cal:
                bg = SUCCESS_COLOR
            else:
                bg = "#2A2A2A"
            btn.config(bg=bg, fg="white")

        name, _ = self.controller.get_spice_at(level, slot)
        disp = "" if is_empty_name(name) else name
        self.spice_name_var.set(disp)

        s_key = slot_sensor_key(level, slot)
        cal_status = "CALIBRATED" if self.controller.is_sensor_calibrated(s_key) else "UNCALIBRATED (Assumed 0.0g)"
        self.slot_title_lbl.config(
            text=f"Configuring Level {level}, Slot {slot}  —  Sensor Status: {cal_status}"
        )

    def get_active_wizard_sensor(self):
        if self.wizard_mode == "BASE":
            return "BASE", spice_backend.BASE_DT_PIN
        return slot_sensor_key(self.current_level, self.current_slot), spice_backend.MUX_DT_PIN

    def save_current_slot_state(self):
        if self.wizard_mode == "BASE":
            self.controller.save_config()
            return

        raw_name = self.spice_name_var.get().strip()
        lvl, loc = self.current_level, self.current_slot
        s_key = slot_sensor_key(lvl, loc)

        if is_empty_name(raw_name):
            self.controller.set_spice_at(lvl, loc, "EMPTY", weight=0.0)
        else:
            if self.controller.is_sensor_calibrated(s_key):
                w = self.controller.raw_to_grams(self.latest_raw_val, s_key)
            else:
                w = 0.0
            self.controller.set_spice_at(lvl, loc, raw_name, weight=w)
        self.controller.save_config()

    def mark_slot_empty_and_next(self):
        if self.wizard_mode == "BASE":
            self.select_canister_slot(1, 1)
            return
        self.spice_name_var.set("EMPTY")
        self.controller.set_spice_at(self.current_level, self.current_slot, "EMPTY", weight=0.0)
        self.controller.save_config()
        self.advance_coordinates(1)

    def save_and_next_step(self):
        if self.wizard_mode == "BASE":
            self.controller.save_config()
            self.select_canister_slot(1, 1)
            return
        if not self.spice_name_var.get().strip():
            self.spice_name_var.set("EMPTY")
        self.save_current_slot_state()
        self.advance_coordinates(1)

    def prev_step(self):
        if self.wizard_mode == "BASE":
            return
        self.save_current_slot_state()
        if self.current_level == 1 and self.current_slot == 1:
            self.select_main_cup()
        else:
            self.advance_coordinates(-1)

    def advance_coordinates(self, step):
        idx = (self.current_level - 1) * SLOTS_PER_LEVEL + (self.current_slot - 1) + step
        total = NUM_LEVELS * SLOTS_PER_LEVEL
        idx = max(0, min(total - 1, idx))
        new_lvl = (idx // SLOTS_PER_LEVEL) + 1
        new_slot = (idx % SLOTS_PER_LEVEL) + 1
        self.select_canister_slot(new_lvl, new_slot)

    def zero_current_sensor(self):
        if self.action_busy:
            return
        self.action_busy = True
        self.zero_btn.config(state="disabled", text="Zeroing...")
        s_key, dt_pin = self.get_active_wizard_sensor()

        def _worker():
            if self.wizard_mode == "CANISTER":
                spice_backend.select_hardware_slot(self.current_level, self.current_slot)
                time.sleep(0.05)
            raw_zero = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.latest_raw_val = raw_zero
            self.after(0, lambda: self._finish_zero(s_key, raw_zero))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_zero(self, s_key, raw_zero):
        self.action_busy = False
        self.zero_btn.config(state="normal", text="1. Zero / Tare Empty")
        cal = self.controller.get_sensor_calibration(s_key)
        cal["offset"] = float(raw_zero)
        self.controller.save_config()
        label = "Main Cup (BASE)" if s_key == "BASE" else f"Level {self.current_level} Slot {self.current_slot}"
        messagebox.showinfo("Zeroed", f"{label} zero offset saved ({raw_zero:,.0f}).\nNow place known weight and tap '2. Calibrate Weight'.")

    def calibrate_current_sensor(self):
        if self.action_busy:
            return
        try:
            known_g = float(int(round(float(self.known_weight_var.get().strip()))))
            if known_g <= 0:
                raise ValueError
            self.known_weight_var.set(str(int(known_g)))
        except ValueError:
            messagebox.showwarning("Invalid Weight", "Enter a positive weight to the nearest whole gram (e.g., 64).")
            return

        self.action_busy = True
        self.cal_btn.config(state="disabled", text="Calibrating...")
        s_key, dt_pin = self.get_active_wizard_sensor()

        def _worker():
            if self.wizard_mode == "CANISTER":
                spice_backend.select_hardware_slot(self.current_level, self.current_slot)
                time.sleep(0.05)
            raw_loaded = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.latest_raw_val = raw_loaded
            self.after(0, lambda: self._finish_calibrate(s_key, known_g, raw_loaded))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_calibrate(self, s_key, known_g, raw_loaded):
        self.action_busy = False
        self.cal_btn.config(state="normal", text="2. Calibrate Weight")
        cal = self.controller.get_sensor_calibration(s_key)
        offset = cal.get("offset", 0.0)
        delta = raw_loaded - offset

        if abs(delta) < 1e-3:
            if not spice_backend.HW_CONNECTED:
                cal["scale"] = 100.0
                cal["calibrated"] = True
                if self.wizard_mode == "CANISTER":
                    name = self.spice_name_var.get().strip()
                    if not is_empty_name(name):
                        self.controller.set_spice_at(self.current_level, self.current_slot, name, weight=known_g)
                    self.select_canister_slot(self.current_level, self.current_slot)
                else:
                    self.select_main_cup()
                self.controller.save_config()
                messagebox.showinfo("Simulated Calibration", f"[Simulation Mode] Calibrated {s_key} to {int(known_g)}g.")
                return

            messagebox.showwarning(
                "No Sensor Change",
                f"Loaded reading ({raw_loaded:,.0f}) matches zero offset ({offset:,.0f}).\n"
                "Zero the empty sensor first, then place the known weight on it."
            )
            return

        cal["scale"] = float(delta / known_g)
        cal["calibrated"] = True

        if self.wizard_mode == "CANISTER":
            name = self.spice_name_var.get().strip()
            if not is_empty_name(name):
                self.controller.set_spice_at(self.current_level, self.current_slot, name, weight=known_g)
            self.select_canister_slot(self.current_level, self.current_slot)
        else:
            self.select_main_cup()

        self.controller.save_config()
        messagebox.showinfo("Calibrated", f"Sensor '{s_key}' calibrated to {int(known_g)}g!")

    def update_ui_from_latest(self):
        if not self.polling_active:
            return
        s_key, _ = self.get_active_wizard_sensor()
        raw_val = self.latest_raw_val
        cal = self.controller.get_sensor_calibration(s_key)
        is_cal = self.controller.is_sensor_calibrated(s_key)
        grams = self.controller.raw_to_grams(raw_val, s_key)

        if is_cal:
            self.live_grams_lbl.config(text=f"{grams:.1f} g (Calibrated)", fg=SUCCESS_COLOR)
        else:
            self.live_grams_lbl.config(text="0.0 g (Uncalibrated -> Assumed 0g)", fg=ACCENT_COLOR)

        self.live_raw_lbl.config(
            text=f"Raw ADC: {int(raw_val):,} | Offset: {cal['offset']:,.0f} | Scale: {cal['scale']:,.2f}"
        )
        self.poll_job = self.after(150, self.update_ui_from_latest)

    def finish_wizard(self):
        self.save_current_slot_state()
        self.stop_polling()
        self.controller.show_frame("HomeView")
        self.controller.refresh_all_canister_weights_async(
            on_complete=lambda: (
                self.controller.save_config(),
                self.controller.frames["HomeView"].on_show()
            )
        )


# --- Load Cell Debug, Multi-Sensor Reader & Known-Weight Calibration View (Threaded) ---
class LoadCellDebugView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.update_job = None
        self.polling_active = False
        self.last_raw_val = 0.0
        self.action_busy = False
        self.route_dirty = True

        self.sensor_mode = "BASE"
        self.selected_level = 1
        self.selected_slot = 1
        self.known_weight_var = tk.StringVar(value="64")

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Back", self.go_back).pack(fill="x", pady=6, padx=5)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=12, pady=6)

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

        readout_card = tk.Frame(self.body, bg=CARD_COLOR, padx=10, pady=6)
        readout_card.pack(fill="x", pady=4)

        self.sensor_title_lbl = tk.Label(readout_card, text="", font=FONT_SUBHEADER, bg=CARD_COLOR, fg=TEXT_COLOR)
        self.sensor_title_lbl.pack(anchor="w")

        self.route_info_lbl = tk.Label(readout_card, text="", font=("Helvetica", 9), bg=CARD_COLOR, fg=TEXT_MUTED)
        self.route_info_lbl.pack(anchor="w", pady=(0, 4))

        vals_row = tk.Frame(readout_card, bg=CARD_COLOR)
        vals_row.pack(fill="x", pady=2)

        self.grams_lbl = tk.Label(vals_row, text="0.0 g", font=("Helvetica", 26, "bold"), bg=CARD_COLOR, fg=ACCENT_COLOR)
        self.grams_lbl.pack(side="left", padx=(0, 20))

        self.raw_lbl = tk.Label(vals_row, text="Raw ADC: 0\nOffset: 0 | Scale: 1.00", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_MUTED, justify="left")
        self.raw_lbl.pack(side="left")

        self.canvas = tk.Canvas(readout_card, bg="#262626", highlightthickness=0, width=560, height=22)
        self.canvas.pack(fill="x", pady=4)

        cal_card = tk.LabelFrame(
            self.body, text=" Calibration (Convert Raw ADC to Grams) ",
            font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR, padx=8, pady=6
        )
        cal_card.pack(fill="x", pady=3)

        top_cal_row = tk.Frame(cal_card, bg=CARD_COLOR)
        top_cal_row.pack(fill="x", pady=2)

        self.tare_btn = tk.Button(
            top_cal_row,
            text="1. Zero / Tare (Empty)",
            font=FONT_BTN,
            bg="#37474F",
            fg="white",
            activebackground=ACCENT_COLOR,
            relief="flat",
            padx=10,
            pady=5,
            command=self.tare_current_sensor
        )
        self.tare_btn.pack(side="left", padx=(0, 10))

        tk.Label(
            top_cal_row, text="Weight (nearest whole g):", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR
        ).pack(side="left", padx=3)

        tk.Entry(
            top_cal_row, textvariable=self.known_weight_var, font=FONT_SUBHEADER,
            bg="#2A2A2A", fg="white", insertbackground="white", width=6
        ).pack(side="left", padx=3)

        tk.Button(
            top_cal_row, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=3,
            command=lambda: VirtualKeyboard(self, self.known_weight_var, "Enter Weight (Nearest Whole Gram)")
        ).pack(side="left", padx=3)

        self.cal_btn = tk.Button(
            top_cal_row,
            text="2. Calibrate Known Weight",
            font=FONT_BTN,
            bg=ACCENT_COLOR,
            fg="white",
            activebackground=ACCENT_COLOR,
            relief="flat",
            padx=10,
            pady=5,
            command=self.calibrate_with_known_weight
        )
        self.cal_btn.pack(side="right", padx=3)

    def get_active_sensor_key(self):
        if self.sensor_mode == "BASE":
            return "BASE"
        return slot_sensor_key(self.selected_level, self.selected_slot)

    def get_active_dt_pin(self):
        return (
            spice_backend.BASE_DT_PIN
            if self.sensor_mode == "BASE"
            else spice_backend.MUX_DT_PIN
        )

    def on_show(self):
        self.route_dirty = True
        self.refresh_controls_ui()
        if not self.polling_active:
            self.polling_active = True
            threading.Thread(target=self._debug_poll_worker, daemon=True).start()
        self.update_sensor_ui()

    def _apply_hardware_route_if_needed(self):
        """Routes the level token and MUX lines synchronously inside the poll thread before reading."""
        if self.route_dirty:
            self.route_dirty = False
            if self.sensor_mode == "BASE":
                spice_backend.deactivate_hardware_slots()
            else:
                spice_backend.select_hardware_slot(self.selected_level, self.selected_slot)
                time.sleep(0.05)

    def _debug_poll_worker(self):
        """Background thread that continuously routes and polls the selected HX711 pin."""
        while self.polling_active:
            if not self.action_busy:
                self._apply_hardware_route_if_needed()
                dt_pin = self.get_active_dt_pin()
                self.last_raw_val = spice_backend.get_average(readings=2, dt_pin=dt_pin)
            time.sleep(0.12)

    def set_sensor_mode(self, mode):
        self.sensor_mode = mode
        self.route_dirty = True
        self.refresh_controls_ui()

    def select_canister(self, level, slot):
        self.selected_level = level
        self.selected_slot = slot
        self.sensor_mode = "MUX"
        self.route_dirty = True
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

    def tare_current_sensor(self):
        if self.action_busy:
            return
        self.action_busy = True
        self.tare_btn.config(state="disabled", text="Zeroing...")
        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()

        def _worker():
            if self.sensor_mode == "MUX":
                spice_backend.select_hardware_slot(self.selected_level, self.selected_slot)
                time.sleep(0.05)
            raw_zero = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.last_raw_val = raw_zero
            self.after(0, lambda: self._finish_tare(sensor_key, raw_zero))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_tare(self, sensor_key, raw_zero):
        self.action_busy = False
        self.tare_btn.config(state="normal", text="1. Zero / Tare (Empty)")
        cal = self.controller.get_sensor_calibration(sensor_key)
        cal["offset"] = float(raw_zero)
        self.controller.save_config()

        messagebox.showinfo(
            "Sensor Zeroed",
            f"Sensor '{sensor_key}' zeroed!\nResting Offset saved as: {raw_zero:,.0f}"
        )

    def calibrate_with_known_weight(self):
        if self.action_busy:
            return
        raw_str = self.known_weight_var.get().strip()
        try:
            known_grams = float(int(round(float(raw_str))))
            if known_grams <= 0:
                raise ValueError
            self.known_weight_var.set(str(int(known_grams)))
        except ValueError:
            messagebox.showwarning(
                "Invalid Weight",
                "Please enter a positive weight to the nearest whole gram (e.g., 64)."
            )
            return

        self.action_busy = True
        self.cal_btn.config(state="disabled", text="Calibrating...")
        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()

        def _worker():
            if self.sensor_mode == "MUX":
                spice_backend.select_hardware_slot(self.selected_level, self.selected_slot)
                time.sleep(0.05)
            raw_loaded = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.last_raw_val = raw_loaded
            self.after(0, lambda: self._finish_calibrate(sensor_key, known_grams, raw_loaded))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_calibrate(self, sensor_key, known_grams, raw_loaded):
        self.action_busy = False
        self.cal_btn.config(state="normal", text="2. Calibrate Known Weight")
        cal = self.controller.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        delta = raw_loaded - offset

        if abs(delta) < 1e-3:
            if not spice_backend.HW_CONNECTED:
                cal["scale"] = 100.0
                cal["calibrated"] = True
                if self.sensor_mode == "MUX":
                    spice_name, _ = self.controller.get_spice_at(self.selected_level, self.selected_slot)
                    if spice_name and not is_empty_name(spice_name):
                        self.controller.spices[spice_name]["weight"] = round(known_grams, 2)
                self.controller.save_config()
                messagebox.showinfo(
                    "Simulated Calibration",
                    f"[Simulation Mode] Calibrated '{sensor_key}' to {int(known_grams)}g."
                )
                return

            messagebox.showwarning(
                "No Change Detected",
                f"Raw reading ({raw_loaded:,.0f}) is identical to the zero offset ({offset:,.0f}).\n\n"
                "Make sure you:\n1. Zero the empty scale first\n2. Place the known weight on the sensor\n3. Verify hardware connection."
            )
            return

        new_scale = delta / known_grams
        cal["scale"] = float(new_scale)
        cal["calibrated"] = True

        if self.sensor_mode == "MUX":
            spice_name, _ = self.controller.get_spice_at(self.selected_level, self.selected_slot)
            if spice_name and not is_empty_name(spice_name):
                self.controller.spices[spice_name]["weight"] = round(known_grams, 2)

        self.controller.save_config()
        messagebox.showinfo(
            "Calibration Saved",
            f"Sensor '{sensor_key}' calibrated to {int(known_grams)}g!\n\n"
            f"Zero Offset: {offset:,.0f}\n"
            f"Loaded Reading: {raw_loaded:,.0f}\n"
            f"Scale Factor: {new_scale:,.2f} counts/g"
        )

    def go_back(self):
        self.polling_active = False
        if self.update_job:
            self.after_cancel(self.update_job)
            self.update_job = None
        threading.Thread(target=spice_backend.deactivate_hardware_slots, daemon=True).start()
        self.controller.show_frame("SettingsView")

    def update_sensor_ui(self):
        if not self.polling_active:
            return
        sensor_key = self.get_active_sensor_key()
        raw_val = self.last_raw_val

        cal = self.controller.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        scale = cal.get("scale", 1.0)
        is_cal = self.controller.is_sensor_calibrated(sensor_key)
        grams = self.controller.raw_to_grams(raw_val, sensor_key)

        if not is_cal:
            self.grams_lbl.config(text="0.0 g (Uncalibrated)", fg=ACCENT_COLOR)
        else:
            self.grams_lbl.config(text=f"{grams:,.1f} g", fg=SUCCESS_COLOR)

        self.raw_lbl.config(
            text=f"Raw ADC: {int(raw_val):,}\nOffset: {offset:,.0f} | Scale: {scale:,.2f} cts/g"
        )

        pct = max(0.0, min(abs(grams) / self.controller.max_capacity, 1.0))
        self.canvas.delete("all")
        w = self.canvas.winfo_width() or 560
        h = 22
        fill_w = w * pct
        self.canvas.create_rectangle(0, 0, fill_w, h, fill=ACCENT_COLOR, outline="")

        self.update_job = self.after(150, self.update_sensor_ui)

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

        tk.Label(dash, text="Spice Rack Station (Sensor-Driven)", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(anchor="w")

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
            self.alert_label.config(text="Low / Uncalibrated Spices:\n- " + "\n- ".join(shown) + extra, fg="#FF8A80")
        else:
            self.alert_label.config(text="All active spice canisters calibrated and adequately filled.", fg=SUCCESS_COLOR)

        total_slots = NUM_LEVELS * SLOTS_PER_LEVEL
        active_count = sum(1 for name in self.controller.spices.keys() if not is_empty_name(name))
        cal_count = sum(1 for k in self.controller.calibrations if k != "BASE" and self.controller.is_sensor_calibrated(k))
        hw_mode = "Hardware Connected (Pi 5)" if spice_backend.HW_CONNECTED else "Simulation Mode (Ubuntu/PC)"
        self.status_lbl.config(
            text=(
                f"Active Canisters: {active_count} of {total_slots} | Calibrated Canister Sensors: {cal_count}\n"
                f"Main Cup Sensor (BASE): {'Calibrated' if self.controller.is_sensor_calibrated('BASE') else 'Uncalibrated (0.0g)'}\n"
                f"Saved Blends: {len(self.controller.seasonings)}\n"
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
        create_nav_btn(side, "Move / Swap", lambda: controller.show_frame("MoveSpiceView"), bg="#37474F").pack(fill="x", pady=5, padx=5)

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

        # Render immediately using cached weights, then refresh in background
        self._render_cards()
        self.controller.refresh_level_weights_async(level, on_complete=self._render_cards)

    def _render_cards(self):
        for w in self.cards_frame.winfo_children():
            w.destroy()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            r = 0 if loc <= 4 else 1
            c = (loc - 1) % 4
            name, data = self.controller.get_spice_at(self.current_level, loc)
            empty = is_empty_name(name)
            s_key = slot_sensor_key(self.current_level, loc)
            cal_ok = self.controller.is_sensor_calibrated(s_key)

            if empty:
                display_text = f"L{self.current_level} - Slot {loc}\n[EMPTY]"
                btn_bg = "#222222"
                btn_state = "disabled"
            else:
                cal_tag = f"{data['weight']:.1f}g" if cal_ok else "0.0g (Uncal)"
                display_text = f"L{self.current_level} - Slot {loc}\n{name}\n\n{cal_tag}"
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
        self.common_spice_var = tk.StringVar(value="Select Common Spice ▼")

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

        self.common_dropdown = tk.OptionMenu(
            btn_row, self.common_spice_var, *COMMON_SPICES,
            command=self.on_common_spice_selected
        )
        self.common_dropdown.config(
            font=FONT_BTN, bg="#333333", fg="white",
            activebackground=ACCENT_COLOR, activeforeground="white",
            highlightthickness=0, relief="flat", width=20, pady=5
        )
        self.common_dropdown["menu"].config(
            font=FONT_BODY, bg="#2A2A2A", fg="white",
            activebackground=ACCENT_COLOR, activeforeground="white"
        )
        self.common_dropdown.pack(side="left", padx=5)

        tk.Button(btn_row, text="Keyboard", font=FONT_BTN, bg="#333", fg="white", relief="flat", padx=10, pady=5,
                  command=lambda: VirtualKeyboard(self, self.new_name_var, "Spice Name")).pack(side="left", padx=5)
        tk.Button(btn_row, text="Set EMPTY", font=FONT_BTN, bg="#37474F", fg="#FF8A80", relief="flat", padx=10, pady=5,
                  command=lambda: self.new_name_var.set("EMPTY")).pack(side="left", padx=5)

        self.sensor_info_lbl = tk.Label(center, text="", font=FONT_BODY, bg=BG_COLOR, fg=TEXT_MUTED)
        self.sensor_info_lbl.pack(pady=8)

        self.save_btn = create_nav_btn(center, "Save & Read Sensor", self.save_spice, bg=ACCENT_COLOR, fg="white", width=22)
        self.save_btn.pack(pady=12)

    def on_common_spice_selected(self, selected_spice):
        self.new_name_var.set(selected_spice)
        self.common_spice_var.set("Select Common Spice ▼")

    def on_show(self):
        lvl, loc = self.controller.target_slot_to_replace
        current_name, _ = self.controller.get_spice_at(lvl, loc)
        display_name = "EMPTY" if is_empty_name(current_name) else current_name
        self.title_lbl.config(text=f"Level {lvl}, Slot {loc} (Current: {display_name})")
        self.new_name_var.set("" if is_empty_name(current_name) else current_name)
        self.common_spice_var.set("Select Common Spice ▼")

        s_key = slot_sensor_key(lvl, loc)
        if self.controller.is_sensor_calibrated(s_key):
            self.sensor_info_lbl.config(text="Reading calibrated sensor...")
            def _read_worker():
                w = self.controller.read_sensor_grams(level=lvl, location=loc, readings=2)
                spice_backend.deactivate_hardware_slots()
                self.after(0, lambda: self.sensor_info_lbl.config(text=f"Calibrated Sensor Reading: {w:.1f}g"))
            threading.Thread(target=_read_worker, daemon=True).start()
        else:
            self.sensor_info_lbl.config(text="Sensor Uncalibrated: Weight will be 0.0g until calibrated.")

    def save_spice(self):
        new_name = self.new_name_var.get().strip()
        if not new_name:
            messagebox.showwarning("Empty Name", "Please enter a spice name or click Set EMPTY.")
            return

        lvl, loc = self.controller.target_slot_to_replace
        self.save_btn.config(state="disabled", text="Reading Sensor...")

        def _save_worker():
            if is_empty_name(new_name):
                self.controller.set_spice_at(lvl, loc, "EMPTY", weight=0.0)
            else:
                self.controller.set_spice_at(lvl, loc, new_name)
            spice_backend.deactivate_hardware_slots()
            self.controller.save_config()
            self.after(0, self._on_save_done)

        threading.Thread(target=_save_worker, daemon=True).start()

    def _on_save_done(self):
        self.save_btn.config(state="normal", text="Save & Read Sensor")
        self.controller.show_frame("IndividualSpicesView")

# --- Move / Swap Spice View ---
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
        self.prompt_lbl = tk.Label(top_bar, text="Step 1: Select Spice to Move / Swap", font=FONT_SUBHEADER, bg=BG_COLOR, fg=ACCENT_COLOR)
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
            self.prompt_lbl.config(text="Step 1: Tap an Active Spice to Move / Swap", fg=TEXT_COLOR)
        else:
            src_data = self.controller.spices[self.selected_source_spice]
            self.prompt_lbl.config(
                text=f"Step 2: Tap Slot to Swap with '{self.selected_source_spice}' (L{src_data['level']}-S{src_data['location']})",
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
        src_data = self.controller.spices[src_name]
        old_level, old_location = src_data["level"], src_data["location"]
        target_was_empty = is_empty_name(occupant_name)

        if not target_was_empty:
            confirm = messagebox.askyesno(
                "Confirm Swap",
                f"Swap '{src_name}' (Level {old_level}, Slot {old_location}) with "
                f"'{occupant_name}' (Level {level}, Slot {location})?"
            )
            if not confirm:
                return

        def _move_worker():
            self.controller.move_spice(src_name, level, location)
            spice_backend.deactivate_hardware_slots()
            self.after(
                0,
                lambda: self._finish_move(
                    src_name, old_level, old_location, level, location, occupant_name, target_was_empty
                )
            )

        threading.Thread(target=_move_worker, daemon=True).start()

    def _finish_move(self, src_name, old_level, old_location, level, location, occupant_name, target_was_empty):
        if target_was_empty:
            messagebox.showinfo(
                "Location Updated",
                f"'{src_name}' moved to Level {level}, Slot {location}.\n"
                f"All saved mixtures using '{src_name}' will now dispense from its new location."
            )
        else:
            messagebox.showinfo(
                "Locations Swapped",
                f"Swapped locations:\n"
                f"• '{src_name}' is now at Level {level}, Slot {location}\n"
                f"• '{occupant_name}' is now at Level {old_level}, Slot {old_location}\n\n"
                f"All saved mixtures will automatically dispense from these updated locations."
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


# --- Dispense Prep View (Threaded Sensor Verification) ---
class DispensePrepView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.grams = 5.0
        self.hold_start_time = None
        self.hold_job = None
        self.verifying = False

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
        self.verifying = False
        self.dispense_btn.config(state="normal", text="DISPENSE")
        item = self.controller.selected_item
        self.title_lbl.config(text=f"Dispensing: {item}")
        self.grams = 5.0
        self.update_label()
        self.error_lbl.config(text="")

        if not self.controller.selected_is_seasoning and item in self.controller.spices:
            d = self.controller.spices[item]
            s_key = slot_sensor_key(d["level"], d["location"])
            cal_txt = "" if self.controller.is_sensor_calibrated(s_key) else " [UNCALIBRATED -> 0g]"
            self.loc_lbl.config(
                text=f"Sensor Weight: {d['weight']:.1f}g{cal_txt} (Level {d['level']}, Slot {d['location']})"
            )

            def _refresh_single():
                self.controller.refresh_canister_weight(d["level"], d["location"])
                spice_backend.deactivate_hardware_slots()
                self.after(0, lambda: self.loc_lbl.config(
                    text=f"Sensor Weight: {d['weight']:.1f}g{cal_txt} (Level {d['level']}, Slot {d['location']})"
                ))

            threading.Thread(target=_refresh_single, daemon=True).start()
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
        if self.verifying:
            return
        self.verifying = True
        self.error_lbl.config(text="")
        self.dispense_btn.config(state="disabled", text="CHECKING SENSORS...")
        target_grams = self.grams

        def _verify_worker():
            if not self.controller.selected_is_seasoning:
                spice_name = self.controller.selected_item
                loaded_key = self.controller.get_loaded_spice_key(spice_name)
                if not loaded_key:
                    self.after(0, lambda: self._finish_verify(error=f"Missing Ingredient: {spice_name} is not loaded on the rack!"))
                    return
                d = self.controller.spices[loaded_key]
                avail = self.controller.refresh_canister_weight(d["level"], d["location"])
                spice_backend.deactivate_hardware_slots()
                if avail < target_grams:
                    self.after(0, lambda: self._finish_verify(
                        error=f"Insufficient {loaded_key}: Needs {target_grams:.1f}g, sensor reads {avail:.1f}g!"
                    ))
                    return
                self.after(0, lambda: self._finish_verify(targets={loaded_key: target_grams}))
                return

            blend = self.controller.seasonings[self.controller.selected_item]
            missing_ingredients = []
            insufficient_ingredients = []
            resolved_targets = {}

            for ingredient_name, ratio in blend.items():
                needed = target_grams * ratio
                loaded_key = self.controller.get_loaded_spice_key(ingredient_name)
                if not loaded_key:
                    missing_ingredients.append(ingredient_name)
                else:
                    d = self.controller.spices[loaded_key]
                    avail = self.controller.refresh_canister_weight(d["level"], d["location"])
                    if avail < needed:
                        insufficient_ingredients.append(
                            f"{loaded_key} (needs {needed:.1f}g, sensor reads {avail:.1f}g)"
                        )
                    else:
                        resolved_targets[loaded_key] = needed

            spice_backend.deactivate_hardware_slots()

            if missing_ingredients:
                self.after(0, lambda: self._finish_verify(
                    error=f"Cannot Dispense — Missing Ingredient(s): {', '.join(missing_ingredients)}"
                ))
                return

            if insufficient_ingredients:
                self.after(0, lambda: self._finish_verify(
                    error=f"Cannot Dispense — Insufficient Ingredient(s): {', '.join(insufficient_ingredients)}"
                ))
                return

            self.after(0, lambda: self._finish_verify(targets=resolved_targets))

        threading.Thread(target=_verify_worker, daemon=True).start()

    def _finish_verify(self, targets=None, error=None):
        self.verifying = False
        self.dispense_btn.config(state="normal", text="DISPENSE")
        if error:
            self.error_lbl.config(text=error)
            return
        self.controller.active_dispense_targets = targets
        self.controller.show_frame("DispensingProgressView")


# --- Closed-Loop Sensor & Continuous Stepper Motor Dispensing View ---
class DispensingProgressView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.bars = []
        self.cancel_requested = False

        self.status_title = tk.Label(self, text="Dispensing in Progress...", font=FONT_HEADER, bg=BG_COLOR, fg=ACCENT_COLOR)
        self.status_title.pack(pady=6)

        self.hw_subtitle = tk.Label(self, text="", font=FONT_BODY, bg=BG_COLOR, fg=TEXT_MUTED)
        self.hw_subtitle.pack(pady=2)

        self.bar_container = tk.Frame(self, bg=BG_COLOR)
        self.bar_container.pack(fill="both", expand=True, padx=10, pady=5)

        self.cancel_btn = tk.Button(self, text="CANCEL DISPENSING (STOP MOTORS)", font=FONT_BTN, bg=ALERT_COLOR, fg="white",
                                    relief="flat", command=self.cancel_dispense, height=2)
        self.cancel_btn.pack(fill="x", padx=15, pady=8)

    def on_show(self):
        self.cancel_requested = False
        stepperMotor.clear_stop()
        self.cancel_btn.config(state="normal", text="CANCEL DISPENSING (STOP MOTORS)")

        for w in self.bar_container.winfo_children():
            w.destroy()
        self.bars.clear()

        queue_keys = list(self.controller.active_dispense_targets.keys())

        for spice_name in queue_keys:
            data = self.controller.spices[spice_name]
            lvl, loc = data["level"], data["location"]
            needed = self.controller.active_dispense_targets[spice_name]

            col = tk.Frame(self.bar_container, bg=CARD_COLOR, padx=6, pady=6)
            col.pack(side="left", fill="both", expand=True, padx=4)

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=60, height=200)
            canvas.pack(fill="both", expand=True, pady=4)

            lbl_text = f"{spice_name}\nL{lvl} - Slot {loc}\n(0.0 / {needed:.1f}g)"
            name_lbl = tk.Label(col, text=lbl_text, font=("Helvetica", 10, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=110)
            name_lbl.pack(side="bottom")

            self.bars.append({"spice": spice_name, "canvas": canvas, "label": name_lbl})
            self.draw_progress(canvas, 0.0, active=False)

        threading.Thread(target=self._dispense_worker, args=(queue_keys,), daemon=True).start()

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

        fill_h = h * (max(0.0, min(100.0, percentage)) / 100.0)
        canvas.create_rectangle(0, h - fill_h, w, h, fill=color, outline="")

    def _dispense_worker(self, queue_keys):
        """
        Runs the stepper motor continuously in its own high-priority loop while
        this worker thread polls the HX711 weight sensors in parallel without
        pausing the motor or blocking the Tkinter GUI.
        """
        use_base_cup = self.controller.is_sensor_calibrated("BASE") and spice_backend.HW_CONNECTED

        for spice_name in queue_keys:
            if self.cancel_requested or stepperMotor.is_stopped():
                break

            target_g = self.controller.active_dispense_targets[spice_name]
            data = self.controller.spices[spice_name]
            lvl, loc = data["level"], data["location"]

            # 1. Select canister level & MUX slot once before starting motor
            spice_backend.select_hardware_slot(lvl, loc)
            time.sleep(0.04)

            # 2. Record starting weights before spinning auger
            start_canister_g = (
                self.controller.read_sensor_grams(level=lvl, location=loc, readings=2, select_slot=False)
                if spice_backend.HW_CONNECTED
                else data["weight"]
            )
            start_base_g = (
                self.controller.read_sensor_grams(is_base=True, readings=2)
                if use_base_cup
                else 0.0
            )

            dispensed_g = 0.0
            self.after(0, lambda s=spice_name, t=target_g, l=lvl, c=loc: self._update_header_ui(s, 0.0, t, l, c))

            # 3. Start uninterrupted continuous stepper rotation + rumble agitator
            spice_backend.set_rumble(True)
            stepperMotor.start_continuous(delay=0.0012)

            try:
                while dispensed_g < target_g and not self.cancel_requested and not stepperMotor.is_stopped():
                    if spice_backend.HW_CONNECTED:
                        cur_canister_g = self.controller.read_sensor_grams(
                            level=lvl, location=loc, readings=1, select_slot=False
                        )
                        canister_loss = 0.0

                        cur_base_g = self.controller.read_sensor_grams(is_base=True, readings=1)
                        cup_gain = max(0.0, cur_base_g - start_base_g)
                        dispensed_g = cup_gain if cup_gain > 0.05 else canister_loss

                        data["weight"] = cur_canister_g
                    else:
                        time.sleep(0.1)
                        step_g = min(0.25, target_g - dispensed_g)
                        dispensed_g += step_g
                        data["weight"] = max(0.0, data["weight"] - step_g)

                    pct = min(100.0, (dispensed_g / target_g) * 100.0)
                    self.after(
                        0,
                        lambda s=spice_name, d=dispensed_g, t=target_g, p=pct, l=lvl, c=loc: self._update_bar_ui(s, d, t, p, l, c)
                    )
            finally:
                stepperMotor.stop_motor()
                spice_backend.set_rumble(False)

        spice_backend.stop_dispensing_hardware()
        self.controller.save_config()

        if not self.cancel_requested:
            self.after(0, self.complete_dispense)

    def _update_header_ui(self, spice_name, dispensed_g, target_g, lvl, loc):
        if self.cancel_requested:
            return
        self.status_title.config(text=f"Dispensing {spice_name}: {dispensed_g:.1f}g / {target_g:.1f}g")
        self.hw_subtitle.config(
            text=f"Motor Running Smoothly | Level {lvl} Token | MUX Slot {loc} (Binary {loc-1:03b})"
        )

    def _update_bar_ui(self, spice_name, dispensed_g, target_g, pct, lvl, loc):
        if self.cancel_requested:
            return
        self._update_header_ui(spice_name, dispensed_g, target_g, lvl, loc)
        bar = self.get_bar_for_spice(spice_name)
        if bar:
            self.draw_progress(bar["canvas"], pct, active=True)
            bar["label"].config(text=f"{spice_name}\nL{lvl} - Slot {loc}\n({dispensed_g:.1f} / {target_g:.1f}g)")

    def cancel_dispense(self):
        if self.cancel_requested:
            return
        self.cancel_requested = True
        self.cancel_btn.config(state="disabled", text="STOPPING MOTORS...")

        def _stop_worker():
            spice_backend.stop_dispensing_hardware()
            self.controller.save_config()
            self.after(0, self._on_cancel_complete)

        threading.Thread(target=_stop_worker, daemon=True).start()

    def _on_cancel_complete(self):
        messagebox.showinfo("Cancelled", "Dispensing cancelled. Stepper and rumble motors stopped immediately.")
        self.controller.show_frame("HomeView")

    def complete_dispense(self):
        self.status_title.config(text="Dispense Complete!")
        messagebox.showinfo("Success", "Target weight reached! All spices dispensed.")
        self.controller.show_frame("HomeView")


# --- Dedicated Current Capacity View (Threaded Sensor Refresh) ---
class CapacityView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=6, padx=5)
        self.refresh_btn = create_nav_btn(side, "Refresh Sensors", self.on_refresh_sensors, bg=ACCENT_COLOR)
        self.refresh_btn.pack(fill="x", pady=6, padx=5)
        create_nav_btn(side, "Calibrate\nSensors", lambda: controller.show_frame("LoadCellDebugView"), bg="#37474F").pack(fill="x", pady=6, padx=5)

        self.container = tk.Frame(self, bg=BG_COLOR)
        self.container.pack(side="right", fill="both", expand=True, padx=10, pady=8)

        top_bar = tk.Frame(self.container, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=2)
        tk.Label(top_bar, text="Canister Sensor Weights", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR).pack(side="left")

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

        self._render_rack()
        self.controller.refresh_level_weights_async(level, on_complete=self._render_rack)

    def _render_rack(self):
        for w in self.rack.winfo_children():
            w.destroy()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            name, data = self.controller.get_spice_at(self.current_level, loc)
            empty = is_empty_name(name)
            s_key = slot_sensor_key(self.current_level, loc)
            is_cal = self.controller.is_sensor_calibrated(s_key)

            weight = 0.0 if (empty or not is_cal) else data["weight"]
            pct = 0.0 if (empty or not is_cal) else min(100.0, (weight / self.controller.max_capacity) * 100.0)

            col = tk.Frame(self.rack, bg=CARD_COLOR, padx=3, pady=5)
            col.pack(side="left", fill="both", expand=True, padx=2)

            tk.Label(col, text=f"S{loc}", font=("Helvetica", 9, "bold"), bg=CARD_COLOR, fg=ACCENT_COLOR).pack()

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=42, height=170)
            canvas.pack(fill="both", expand=True, pady=4)

            bar_color = "#333333" if (empty or not is_cal) else (ALERT_COLOR if pct < 20 else SUCCESS_COLOR)
            h = 170
            fill_h = h * (pct / 100.0)
            canvas.create_rectangle(0, h - fill_h, 80, h, fill=bar_color, outline="")

            if empty:
                info_text = "0g\n(EMPTY)"
            elif not is_cal:
                info_text = "0.0g\n(Uncal)"
            else:
                info_text = f"{weight:.1f}g\n({pct:.0f}%)"

            display_name = "EMPTY" if empty else name
            tk.Label(col, text=info_text, font=("Helvetica", 8), bg=CARD_COLOR, fg=TEXT_MUTED).pack()
            tk.Label(col, text=display_name, font=("Helvetica", 8, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=62).pack(side="bottom")

    def on_refresh_sensors(self):
        self.refresh_btn.config(state="disabled", text="Polling...")
        self.controller.refresh_all_canister_weights_async(
            on_complete=lambda: (
                self.controller.save_config(),
                self.refresh_btn.config(state="normal", text="Refresh Sensors"),
                self._render_rack()
            )
        )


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

        tk.Button(grid, text="Re-run Setup & Calibration Wizard\n(Main Cup + 3 Levels x 8 Slots)", font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR,
                  command=lambda: controller.show_frame("InitialSetupView")).grid(row=0, column=0, padx=8, pady=6, sticky="nsew")

        self.refresh_all_btn = tk.Button(grid, text="Refresh All Canister Weights\n(Pull Live from Sensors)", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                                         command=self.handle_refresh_weights)
        self.refresh_all_btn.grid(row=0, column=1, padx=8, pady=6, sticky="nsew")

        tk.Button(grid, text="Purge / Clean Motors\n(Spin 1 Rev)", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                  command=self.test_stepper_motor).grid(row=1, column=0, padx=8, pady=6, sticky="nsew")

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

    def handle_refresh_weights(self):
        self.refresh_all_btn.config(state="disabled", text="Polling All Sensors...")
        self.controller.refresh_all_canister_weights_async(
            on_complete=lambda: (
                self.controller.save_config(),
                self.refresh_all_btn.config(state="normal", text="Refresh All Canister Weights\n(Pull Live from Sensors)"),
                messagebox.showinfo("Sensors Polled", "All canister weights refreshed from calibrated sensors (uncalibrated sensors set to 0.0g).")
            )
        )

    def test_stepper_motor(self):
        messagebox.showinfo("Motor Test", "Spinning stepper motor smoothly for one revolution...")
        spice_backend.run_motor_test()


# --- Load Cell Debug, Multi-Sensor Reader & Known-Weight Calibration View (Threaded) ---
class LoadCellDebugView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.update_job = None
        self.polling_active = False
        self.last_raw_val = 0.0
        self.action_busy = False

        self.sensor_mode = "BASE"
        self.selected_level = 1
        self.selected_slot = 1
        self.known_weight_var = tk.StringVar(value="64")

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Back", self.go_back).pack(fill="x", pady=6, padx=5)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=12, pady=6)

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

        readout_card = tk.Frame(self.body, bg=CARD_COLOR, padx=10, pady=6)
        readout_card.pack(fill="x", pady=4)

        self.sensor_title_lbl = tk.Label(readout_card, text="", font=FONT_SUBHEADER, bg=CARD_COLOR, fg=TEXT_COLOR)
        self.sensor_title_lbl.pack(anchor="w")

        self.route_info_lbl = tk.Label(readout_card, text="", font=("Helvetica", 9), bg=CARD_COLOR, fg=TEXT_MUTED)
        self.route_info_lbl.pack(anchor="w", pady=(0, 4))

        vals_row = tk.Frame(readout_card, bg=CARD_COLOR)
        vals_row.pack(fill="x", pady=2)

        self.grams_lbl = tk.Label(vals_row, text="0.0 g", font=("Helvetica", 26, "bold"), bg=CARD_COLOR, fg=ACCENT_COLOR)
        self.grams_lbl.pack(side="left", padx=(0, 20))

        self.raw_lbl = tk.Label(vals_row, text="Raw ADC: 0\nOffset: 0 | Scale: 1.00", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_MUTED, justify="left")
        self.raw_lbl.pack(side="left")

        self.canvas = tk.Canvas(readout_card, bg="#262626", highlightthickness=0, width=560, height=22)
        self.canvas.pack(fill="x", pady=4)

        cal_card = tk.LabelFrame(
            self.body, text=" Calibration (Convert Raw ADC to Grams) ",
            font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR, padx=8, pady=6
        )
        cal_card.pack(fill="x", pady=3)

        top_cal_row = tk.Frame(cal_card, bg=CARD_COLOR)
        top_cal_row.pack(fill="x", pady=2)

        self.tare_btn = tk.Button(
            top_cal_row,
            text="1. Zero / Tare (Empty)",
            font=FONT_BTN,
            bg="#37474F",
            fg="white",
            activebackground=ACCENT_COLOR,
            relief="flat",
            padx=10,
            pady=5,
            command=self.tare_current_sensor
        )
        self.tare_btn.pack(side="left", padx=(0, 10))

        tk.Label(
            top_cal_row, text="Weight (nearest whole g):", font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_COLOR
        ).pack(side="left", padx=3)

        tk.Entry(
            top_cal_row, textvariable=self.known_weight_var, font=FONT_SUBHEADER,
            bg="#2A2A2A", fg="white", insertbackground="white", width=6
        ).pack(side="left", padx=3)

        tk.Button(
            top_cal_row, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=3,
            command=lambda: VirtualKeyboard(self, self.known_weight_var, "Enter Weight (Nearest Whole Gram)")
        ).pack(side="left", padx=3)

        self.cal_btn = tk.Button(
            top_cal_row,
            text="2. Calibrate Known Weight",
            font=FONT_BTN,
            bg=ACCENT_COLOR,
            fg="white",
            activebackground=ACCENT_COLOR,
            relief="flat",
            padx=10,
            pady=5,
            command=self.calibrate_with_known_weight
        )
        self.cal_btn.pack(side="right", padx=3)

    def get_active_sensor_key(self):
        if self.sensor_mode == "BASE":
            return "BASE"
        return slot_sensor_key(self.selected_level, self.selected_slot)

    def get_active_dt_pin(self):
        return (
            spice_backend.BASE_DT_PIN
            if self.sensor_mode == "BASE"
            else spice_backend.MUX_DT_PIN
        )

    def on_show(self):
        self.set_sensor_mode(self.sensor_mode)
        if not self.polling_active:
            self.polling_active = True
            threading.Thread(target=self._debug_poll_worker, daemon=True).start()
        self.update_sensor_ui()

    def _debug_poll_worker(self):
        """Background thread that continuously polls the selected HX711 pin."""
        while self.polling_active:
            if not self.action_busy:
                dt_pin = self.get_active_dt_pin()
                self.last_raw_val = spice_backend.get_average(readings=2, dt_pin=dt_pin)
            time.sleep(0.12)

    def set_sensor_mode(self, mode):
        self.sensor_mode = mode
        if mode == "BASE":
            threading.Thread(target=spice_backend.deactivate_hardware_slots, daemon=True).start()
        else:
            lvl, slot = self.selected_level, self.selected_slot
            threading.Thread(target=spice_backend.select_hardware_slot, args=(lvl, slot), daemon=True).start()
        self.refresh_controls_ui()

    def select_canister(self, level, slot):
        self.selected_level = level
        self.selected_slot = slot
        if self.sensor_mode != "MUX":
            self.sensor_mode = "MUX"
        threading.Thread(target=spice_backend.select_hardware_slot, args=(level, slot), daemon=True).start()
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

    def tare_current_sensor(self):
        if self.action_busy:
            return
        self.action_busy = True
        self.tare_btn.config(state="disabled", text="Zeroing...")
        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()

        def _worker():
            raw_zero = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.last_raw_val = raw_zero
            self.after(0, lambda: self._finish_tare(sensor_key, raw_zero))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_tare(self, sensor_key, raw_zero):
        self.action_busy = False
        self.tare_btn.config(state="normal", text="1. Zero / Tare (Empty)")
        cal = self.controller.get_sensor_calibration(sensor_key)
        cal["offset"] = float(raw_zero)
        self.controller.save_config()

        messagebox.showinfo(
            "Sensor Zeroed",
            f"Sensor '{sensor_key}' zeroed!\nResting Offset saved as: {raw_zero:,.0f}"
        )

    def calibrate_with_known_weight(self):
        if self.action_busy:
            return
        raw_str = self.known_weight_var.get().strip()
        try:
            known_grams = float(int(round(float(raw_str))))
            if known_grams <= 0:
                raise ValueError
            self.known_weight_var.set(str(int(known_grams)))
        except ValueError:
            messagebox.showwarning(
                "Invalid Weight",
                "Please enter a positive weight to the nearest whole gram (e.g., 64)."
            )
            return

        self.action_busy = True
        self.cal_btn.config(state="disabled", text="Calibrating...")
        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()

        def _worker():
            raw_loaded = spice_backend.get_average(readings=4, dt_pin=dt_pin)
            self.last_raw_val = raw_loaded
            self.after(0, lambda: self._finish_calibrate(sensor_key, known_grams, raw_loaded))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_calibrate(self, sensor_key, known_grams, raw_loaded):
        self.action_busy = False
        self.cal_btn.config(state="normal", text="2. Calibrate Known Weight")
        cal = self.controller.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        delta = raw_loaded - offset

        if abs(delta) < 1e-3:
            if not spice_backend.HW_CONNECTED:
                cal["scale"] = 100.0
                cal["calibrated"] = True
                if self.sensor_mode == "MUX":
                    spice_name, _ = self.controller.get_spice_at(self.selected_level, self.selected_slot)
                    if spice_name and not is_empty_name(spice_name):
                        self.controller.spices[spice_name]["weight"] = round(known_grams, 2)
                self.controller.save_config()
                messagebox.showinfo(
                    "Simulated Calibration",
                    f"[Simulation Mode] Calibrated '{sensor_key}' to {int(known_grams)}g."
                )
                return

            messagebox.showwarning(
                "No Change Detected",
                f"Raw reading ({raw_loaded:,.0f}) is identical to the zero offset ({offset:,.0f}).\n\n"
                "Make sure you:\n1. Zero the empty scale first\n2. Place the known weight on the sensor\n3. Verify hardware connection."
            )
            return

        new_scale = delta / known_grams
        cal["scale"] = float(new_scale)
        cal["calibrated"] = True

        if self.sensor_mode == "MUX":
            spice_name, _ = self.controller.get_spice_at(self.selected_level, self.selected_slot)
            if spice_name and not is_empty_name(spice_name):
                self.controller.spices[spice_name]["weight"] = round(known_grams, 2)

        self.controller.save_config()
        messagebox.showinfo(
            "Calibration Saved",
            f"Sensor '{sensor_key}' calibrated to {int(known_grams)}g!\n\n"
            f"Zero Offset: {offset:,.0f}\n"
            f"Loaded Reading: {raw_loaded:,.0f}\n"
            f"Scale Factor: {new_scale:,.2f} counts/g"
        )

    def go_back(self):
        self.polling_active = False
        if self.update_job:
            self.after_cancel(self.update_job)
            self.update_job = None
        threading.Thread(target=spice_backend.deactivate_hardware_slots, daemon=True).start()
        self.controller.show_frame("SettingsView")

    def update_sensor_ui(self):
        if not self.polling_active:
            return
        sensor_key = self.get_active_sensor_key()
        raw_val = self.last_raw_val

        cal = self.controller.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        scale = cal.get("scale", 1.0)
        is_cal = self.controller.is_sensor_calibrated(sensor_key)
        grams = self.controller.raw_to_grams(raw_val, sensor_key)

        if not is_cal:
            self.grams_lbl.config(text="0.0 g (Uncalibrated)", fg=ACCENT_COLOR)
        else:
            self.grams_lbl.config(text=f"{grams:,.1f} g", fg=SUCCESS_COLOR)

        self.raw_lbl.config(
            text=f"Raw ADC: {int(raw_val):,}\nOffset: {offset:,.0f} | Scale: {scale:,.2f} cts/g"
        )

        pct = max(0.0, min(abs(grams) / self.controller.max_capacity, 1.0))
        self.canvas.delete("all")
        w = self.canvas.winfo_width() or 560
        h = 22
        fill_w = w * pct
        self.canvas.create_rectangle(0, 0, fill_w, h, fill=ACCENT_COLOR, outline="")

        self.update_job = self.after(150, self.update_sensor_ui)

def on_closing_app():
    spice_backend.cleanup_gpio()
    app.destroy()


if __name__ == "__main__":
    app = SpiceApp()
    app.protocol("WM_DELETE_WINDOW", on_closing_app)
    app.mainloop()
