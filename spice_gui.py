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

DEFAULT_STARTER_SPICES = []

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


class InsufficientSpiceError(ValueError):
    """Raised when requested spice or blend ingredient grams exceed available canister weight."""


def is_empty_name(name):
    return not name or name.strip().upper().startswith("EMPTY")


def empty_key(level, location):
    return f"EMPTY_L{level}_S{location}"


def slot_sensor_key(level, location):
    return f"L{level}_S{location}"


class VirtualKeyboard(tk.Frame):
    def __init__(self, parent, target_var, title="Enter Text"):
        root = parent.winfo_toplevel()
        super().__init__(root, bg="#000000")
        self.parent = parent
        self.target_var = target_var

        self.was_polling = False
        if hasattr(parent, "polling_active") and parent.polling_active:
            self.was_polling = True
            parent.polling_active = False

        self.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.tkraise()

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


class CommonSpicePicker(tk.Frame):
    """Touch-friendly modal overlay for selecting from COMMON_SPICES on 800x480 screens."""
    def __init__(self, parent, target_var, title="Select Common Spice"):
        root = parent.winfo_toplevel()
        super().__init__(root, bg="#000000")
        self.parent = parent
        self.target_var = target_var

        self.was_polling = False
        if hasattr(parent, "polling_active") and parent.polling_active:
            self.was_polling = True
            parent.polling_active = False

        self.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.tkraise()

        top_bar = tk.Frame(self, bg="#1A1A1A", padx=12, pady=8)
        top_bar.pack(fill="x", padx=10, pady=(10, 4))

        tk.Label(
            top_bar, text=title, font=FONT_SUBHEADER, bg="#1A1A1A", fg=ACCENT_COLOR
        ).pack(side="left")

        tk.Button(
            top_bar, text="Cancel", font=FONT_BTN, bg=ALERT_COLOR, fg="white",
            relief="flat", width=8, command=self.close_picker
        ).pack(side="right")

        body = tk.Frame(self, bg=CARD_COLOR, bd=2, relief="ridge")
        body.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        self.canvas = tk.Canvas(body, bg=CARD_COLOR, highlightthickness=0)
        scrollbar = tk.Scrollbar(body, orient="vertical", command=self.canvas.yview, width=28)
        self.grid_frame = tk.Frame(self.canvas, bg=CARD_COLOR, padx=6, pady=6)

        self.grid_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas_win = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width)
        )
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        cols = 3
        for idx, spice in enumerate(COMMON_SPICES):
            r = idx // cols
            c = idx % cols
            btn = tk.Button(
                self.grid_frame, text=spice, font=FONT_BTN,
                bg="#2C2C2C", fg="white",
                activebackground=ACCENT_COLOR, activeforeground="white",
                relief="flat", pady=10, wraplength=210,
                command=lambda s=spice: self.select_spice(s)
            )
            btn.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")

        for c in range(cols):
            self.grid_frame.grid_columnconfigure(c, weight=1)

    def select_spice(self, spice):
        self.target_var.set(spice)
        self.close_picker()

    def close_picker(self):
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


class RearrangeMixturesModal(tk.Frame):
    """Touch-friendly modal overlay for swapping two mixtures by selecting 1 then 2."""
    def __init__(self, parent, controller, on_done=None):
        root = parent.winfo_toplevel()
        super().__init__(root, bg="#000000")
        self.parent = parent
        self.controller = controller
        self.on_done = on_done

        self.order = list(self.controller.seasonings.keys())
        self.first_selected = None

        self.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.tkraise()

        top_bar = tk.Frame(self, bg="#1A1A1A", padx=12, pady=8)
        top_bar.pack(fill="x", padx=10, pady=(10, 4))

        self.prompt_lbl = tk.Label(
            top_bar, text="Step 1: Tap First Mixture to Swap", font=FONT_SUBHEADER,
            bg="#1A1A1A", fg=ACCENT_COLOR
        )
        self.prompt_lbl.pack(side="left")

        tk.Button(
            top_bar, text="Done", font=FONT_BTN, bg=SUCCESS_COLOR, fg="white",
            relief="flat", width=8, command=self.close_modal
        ).pack(side="right")

        body = tk.Frame(self, bg=CARD_COLOR, bd=2, relief="ridge", padx=10, pady=8)
        body.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        self.grid_frame = tk.Frame(body, bg=CARD_COLOR)
        self.grid_frame.pack(fill="both", expand=True)

        self.render_grid()

    def render_grid(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()

        if not self.first_selected:
            self.prompt_lbl.config(text="Step 1: Tap First Mixture to Swap", fg=ACCENT_COLOR)
        else:
            self.prompt_lbl.config(
                text=f"Step 2: Tap Mixture to Swap with '{self.first_selected}'", fg="#81C784"
            )

        cols = 3
        for idx, name in enumerate(self.order):
            r = idx // cols
            c = idx % cols
            is_first = (name == self.first_selected)
            recipe = self.controller.seasonings.get(name, {})
            ing_str = ", ".join(recipe.keys())

            btn = tk.Button(
                self.grid_frame,
                text=f"#{idx + 1}  {name}\n\n{ing_str}",
                font=FONT_BTN,
                bg=ACCENT_COLOR if is_first else "#2A2A2A",
                fg="white",
                relief="ridge",
                wraplength=185,
                command=lambda n=name: self.on_tile_clicked(n)
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            self.grid_frame.grid_columnconfigure(c, weight=1)
            self.grid_rowconfigure(r, weight=1)

    def on_tile_clicked(self, name):
        if not self.first_selected:
            self.first_selected = name
            self.render_grid()
            return

        if name == self.first_selected:
            self.first_selected = None
            self.render_grid()
            return

        i = self.order.index(self.first_selected)
        j = self.order.index(name)
        self.order[i], self.order[j] = self.order[j], self.order[i]

        self.controller.seasonings = {
            k: self.controller.seasonings[k] for k in self.order if k in self.controller.seasonings
        }
        self.controller.save_config()

        self.first_selected = None
        self.render_grid()
        if self.on_done:
            self.on_done()

    def close_modal(self):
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

        self.calibrations = {}
        self.init_default_calibrations()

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
        self.target_slot_to_replace = None
        self.spice_to_move = None
        self.editing_mixture_name = None
        self.temp_seasoning_spices = []
        self.temp_seasoning_ratios = {}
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
        if not self.is_sensor_calibrated(sensor_key):
            return 0.0
        cal = self.get_sensor_calibration(sensor_key)
        offset = cal.get("offset", 0.0)
        scale = cal.get("scale", 1.0)
        grams = (raw_val - offset) / scale
        return max(0.0, round(grams, 2))

    def read_sensor_grams(self, level=None, location=None, is_base=False, readings=2, select_slot=True):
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

    def read_base_cup_unclamped_grams(self, readings=2):
        if not self.is_sensor_calibrated("BASE"):
            return None
        raw = spice_backend.read_base_cup(readings=readings)
        if raw == 0:
            return None
        cal = self.get_sensor_calibration("BASE")
        offset = cal.get("offset", 0.0)
        scale = cal.get("scale", 1.0)
        if abs(scale) < 1e-6:
            return None
        return round((raw - offset) / scale, 2)

    def refresh_canister_weight(self, level, location):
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
        def _worker():
            self.refresh_all_canister_weights()
            if on_complete:
                self.after(0, on_complete)

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_level_weights_async(self, level, on_complete=None):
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
                self.spices[empty_key(lvl, loc)] = {
                    "weight": 0.0,
                    "level": lvl,
                    "location": loc
                }

    def ensure_all_slots_populated(self):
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
        for f in self.frames.values():
            if hasattr(f, "on_hide"):
                f.on_hide()
        frame = self.frames[page_name]
        if hasattr(frame, "on_show"):
            frame.on_show()
        frame.tkraise()

    def poll_active_level_once(self, level, stop_check=None, on_slot_updated=None):
        if not hasattr(self, "_level_poll_lock"):
            self._level_poll_lock = threading.Lock()

        if not self._level_poll_lock.acquire(blocking=False):
            return

        try:
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                if stop_check and stop_check():
                    return

                name, data = self.get_spice_at(level, loc)
                if not name or is_empty_name(name):
                    if data is not None:
                        data["weight"] = 0.0
                    continue

                s_key = slot_sensor_key(level, loc)
                if not self.is_sensor_calibrated(s_key):
                    data["weight"] = 0.0
                    continue

                if spice_backend.HW_CONNECTED:
                    raw = spice_backend.read_canister(
                        level, loc, readings=1, settle_delay=0.05, select_slot=True
                    )
                    if raw not in (0, 8388607, -8388608):
                        data["weight"] = self.raw_to_grams(raw, s_key)

                if on_slot_updated and not (stop_check and stop_check()):
                    self.after(0, on_slot_updated)
        finally:
            self._level_poll_lock.release()

    def get_loaded_spice_key(self, ingredient_name):
        for name in self.spices.keys():
            if not is_empty_name(name) and name.lower() == ingredient_name.lower():
                return name
        return None

    def get_missing_ingredients(self, blend_name):
        blend = self.seasonings.get(blend_name, {})
        missing = []
        for ingredient_name in blend.keys():
            loaded_key = self.get_loaded_spice_key(ingredient_name)
            if not loaded_key:
                missing.append(ingredient_name)
        return missing

    def get_spice_at(self, level, location):
        for name, data in self.spices.items():
            if data.get("level") == level and data.get("location") == location:
                return name, data
        return None, None

    def set_spice_at(self, level, location, new_name, weight=None):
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

    def remove_spice_at(self, level, location):
        name, _ = self.get_spice_at(level, location)
        if not name or is_empty_name(name):
            return False
        self.set_spice_at(level, location, "EMPTY", weight=0.0)
        self.save_config()
        return True

    def remove_mixture(self, mixture_name):
        if mixture_name in self.seasonings:
            del self.seasonings[mixture_name]
            if self.selected_item == mixture_name and self.selected_is_seasoning:
                self.selected_item = None
                self.selected_is_seasoning = False
            self.save_config()
            return True
        return False

    def move_spice(self, spice_name, target_level, target_location):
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
        self.known_weight_var = tk.StringVar(value="")

        header = tk.Frame(self, bg=BG_COLOR)
        header.pack(fill="x", padx=12, pady=4)
        tk.Label(header, text="Setup & Calibration Wizard", font=FONT_HEADER, bg=BG_COLOR, fg=ACCENT_COLOR).pack(side="left")

        self.tab_holder = tk.Frame(header, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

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

        self.card = tk.Frame(self, bg=CARD_COLOR, padx=14, pady=8)
        self.card.pack(fill="both", expand=True, padx=12, pady=4)

        self.slot_title_lbl = tk.Label(self.card, text="", font=FONT_SUBHEADER, bg=CARD_COLOR, fg=TEXT_COLOR)
        self.slot_title_lbl.pack(anchor="w", pady=(0, 4))

        self.name_row = tk.Frame(self.card, bg=CARD_COLOR)
        self.name_row.pack(fill="x", pady=4)

        self.name_lbl = tk.Label(self.name_row, text="Spice Name:", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, width=10, anchor="w")
        self.name_lbl.pack(side="left")
        self.name_entry = tk.Entry(
            self.name_row, textvariable=self.spice_name_var, font=FONT_SUBHEADER,
            bg="#2A2A2A", fg="white", insertbackground="white", width=14
        )
        self.name_entry.pack(side="left", padx=4, fill="x", expand=True)

        self.common_dropdown = tk.Button(
            self.name_row, text="Common Spices ▼", font=FONT_BTN,
            bg="#333333", fg="white", activebackground=ACCENT_COLOR, activeforeground="white",
            relief="flat", padx=8,
            command=lambda: CommonSpicePicker(self, self.spice_name_var, "Select Common Spice")
        )
        self.common_dropdown.pack(side="left", padx=3)

        self.kb_name_btn = tk.Button(
            self.name_row, text="KB", font=FONT_BTN, bg="#444", fg="white", relief="flat", width=4,
            command=lambda: VirtualKeyboard(self, self.spice_name_var, "Enter Spice Name")
        )
        self.kb_name_btn.pack(side="left", padx=3)

        self.empty_btn = tk.Button(
            self.name_row, text="EMPTY (Skip)", font=FONT_BTN, bg="#37474F", fg="#FF8A80", relief="flat", padx=8,
            command=self.mark_slot_empty_and_next
        )
        self.empty_btn.pack(side="left", padx=4)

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
        if self.route_dirty:
            self.route_dirty = False
            if self.wizard_mode == "BASE":
                spice_backend.deactivate_hardware_slots()
            else:
                spice_backend.select_hardware_slot(self.current_level, self.current_slot)
                time.sleep(0.05)

    def _sensor_poll_worker(self):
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
            messagebox.showwarning("Invalid Weight", "Enter a positive weight to the nearest whole gram.")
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


class IndividualSpicesView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1
        self.polling_active = False
        self.ui_job = None
        self.worker_thread = None
        self.slot_buttons = {}
        self.remove_mode = False

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)

        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=4, padx=5)
        create_nav_btn(side, "Add Spice", self.open_add_spice, bg=ACCENT_COLOR).pack(fill="x", pady=4, padx=5)
        create_nav_btn(side, "Change Spice", lambda: controller.show_frame("ReplaceSpiceSelectView")).pack(fill="x", pady=4, padx=5)
        create_nav_btn(side, "Move / Swap", lambda: controller.show_frame("MoveSpiceView"), bg="#37474F").pack(fill="x", pady=4, padx=5)
        self.remove_btn = create_nav_btn(side, "Remove Spice", self.toggle_remove_mode, bg="#6A1B1A")
        self.remove_btn.pack(fill="x", pady=4, padx=5)

        self.main_area = tk.Frame(self, bg=BG_COLOR)
        self.main_area.pack(side="right", fill="both", expand=True, padx=10, pady=8)

        top_bar = tk.Frame(self.main_area, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=2)
        self.header_lbl = tk.Label(top_bar, text="Select Spice to Dispense", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR)
        self.header_lbl.pack(side="left")

        self.tab_holder = tk.Frame(top_bar, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.cards_frame = tk.Frame(self.main_area, bg=BG_COLOR)
        self.cards_frame.pack(fill="both", expand=True, pady=5)

        self._build_card_grid()

    def _build_card_grid(self):
        for w in self.cards_frame.winfo_children():
            w.destroy()
        self.slot_buttons.clear()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            r = 0 if loc <= 4 else 1
            c = (loc - 1) % 4
            btn = tk.Button(
                self.cards_frame, text="", font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR,
                relief="ridge", bd=2, activebackground=ACCENT_COLOR, wraplength=130,
                command=lambda s=loc: self._on_slot_clicked(s)
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            self.cards_frame.grid_columnconfigure(c, weight=1)
            self.cards_frame.grid_rowconfigure(r, weight=1)
            self.slot_buttons[loc] = btn

    def _find_first_empty_slot(self):
        for loc in range(1, SLOTS_PER_LEVEL + 1):
            name, _ = self.controller.get_spice_at(self.current_level, loc)
            if is_empty_name(name):
                return (self.current_level, loc)

        for lvl in range(1, NUM_LEVELS + 1):
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                name, _ = self.controller.get_spice_at(lvl, loc)
                if is_empty_name(name):
                    return (lvl, loc)

        return None

    def open_add_spice(self):
        target_slot = self._find_first_empty_slot()
        if not target_slot:
            messagebox.showinfo("Rack Full", "All slots on the rack already have a spice assigned.")
            return
        self.on_hide()
        self.controller.target_slot_to_replace = target_slot
        self.controller.show_frame("ReplaceSpiceInputView")

    def toggle_remove_mode(self):
        self.remove_mode = not self.remove_mode
        if self.remove_mode:
            self.header_lbl.config(text="Tap a Spice to Remove", fg="#FF8A80")
            self.remove_btn.config(text="Cancel Remove", bg=ALERT_COLOR)
        else:
            self.header_lbl.config(text="Select Spice to Dispense", fg=TEXT_COLOR)
            self.remove_btn.config(text="Remove Spice", bg="#6A1B1A")
        self._update_cards_in_place()

    def on_show(self):
        self.remove_mode = False
        self.header_lbl.config(text="Select Spice to Dispense", fg=TEXT_COLOR)
        self.remove_btn.config(text="Remove Spice", bg="#6A1B1A")
        self.polling_active = True
        self.switch_level(self.current_level)
        if self.worker_thread is None or not self.worker_thread.is_alive():
            self.worker_thread = threading.Thread(target=self._poll_worker, daemon=True)
            self.worker_thread.start()
        self._schedule_ui_refresh()

    def on_hide(self):
        self.remove_mode = False
        self.polling_active = False
        if self.ui_job:
            self.after_cancel(self.ui_job)
            self.ui_job = None

    def _poll_worker(self):
        while self.polling_active:
            lvl = self.current_level
            self.controller.poll_active_level_once(
                lvl, stop_check=lambda: (not self.polling_active or self.current_level != lvl)
            )
            time.sleep(1.0)

    def _schedule_ui_refresh(self):
        if not self.polling_active:
            return
        self._update_cards_in_place()
        self.ui_job = self.after(1000, self._schedule_ui_refresh)

    def switch_level(self, level):
        self.current_level = level
        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()
        self._update_cards_in_place()

    def _update_cards_in_place(self):
        labelled_slots = []
        for loc in range(1, SLOTS_PER_LEVEL + 1):
            name, data = self.controller.get_spice_at(self.current_level, loc)
            if not is_empty_name(name):
                labelled_slots.append((loc, name, data))

        for idx in range(1, SLOTS_PER_LEVEL + 1):
            btn = self.slot_buttons.get(idx)
            if not btn:
                continue

            if idx <= len(labelled_slots):
                loc, name, data = labelled_slots[idx - 1]
                s_key = slot_sensor_key(self.current_level, loc)
                cal_ok = self.controller.is_sensor_calibrated(s_key)
                cal_tag = f"{data['weight']:.1f}g" if cal_ok else "0.0g (Uncal)"

                if self.remove_mode:
                    display_text = f"REMOVE\n{name}\n(L{self.current_level}-S{loc})"
                    btn_bg = "#5D1919"
                else:
                    display_text = f"L{self.current_level} - Slot {loc}\n{name}\n\n{cal_tag}"
                    btn_bg = CARD_COLOR

                btn.config(
                    text=display_text,
                    bg=btn_bg,
                    relief="ridge",
                    bd=2,
                    state="normal",
                    command=lambda s=loc: self._on_slot_clicked(s)
                )
            else:
                btn.config(text="", bg=BG_COLOR, relief="flat", bd=0, state="disabled")

    def _on_slot_clicked(self, loc):
        name, _ = self.controller.get_spice_at(self.current_level, loc)
        if not name or is_empty_name(name):
            return

        if self.remove_mode:
            confirm = messagebox.askyesno(
                "Remove Spice",
                f"Remove '{name}' from Level {self.current_level}, Slot {loc} and set the slot to EMPTY?"
            )
            if confirm:
                self.controller.remove_spice_at(self.current_level, loc)
                self.remove_mode = False
                self.header_lbl.config(text="Select Spice to Dispense", fg=TEXT_COLOR)
                self.remove_btn.config(text="Remove Spice", bg="#6A1B1A")
                self._update_cards_in_place()
            return

        self.select_spice(name)

    def select_spice(self, name):
        self.on_hide()
        self.controller.selected_item = name
        self.controller.selected_is_seasoning = False
        self.controller.show_frame("DispensePrepView")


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

        self.common_dropdown = tk.Button(
            btn_row, text="Common Spices ▼", font=FONT_BTN,
            bg="#333333", fg="white", activebackground=ACCENT_COLOR, activeforeground="white",
            relief="flat", padx=10, pady=5,
            command=lambda: CommonSpicePicker(self, self.new_name_var, "Select Common Spice")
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

    def on_show(self):
        lvl, loc = self.controller.target_slot_to_replace
        current_name, _ = self.controller.get_spice_at(lvl, loc)
        display_name = "EMPTY" if is_empty_name(current_name) else current_name
        self.title_lbl.config(text=f"Level {lvl}, Slot {loc} (Current: {display_name})")
        self.new_name_var.set("" if is_empty_name(current_name) else current_name)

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


class SeasoningsView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.mode = "DISPENSE"
        self.swap_source = None

        side = tk.Frame(self, bg=CARD_COLOR, width=150)
        side.pack(side="left", fill="y", padx=5, pady=5)
        side.pack_propagate(False)
        create_nav_btn(side, "Home", lambda: controller.show_frame("HomeView")).pack(fill="x", pady=3, padx=5)
        create_nav_btn(side, "+ Add New", self.start_new_mixture, bg=ACCENT_COLOR).pack(fill="x", pady=3, padx=5)
        self.swap_btn = create_nav_btn(side, "Swap Order", lambda: self.toggle_mode("SWAP"), bg="#37474F")
        self.swap_btn.pack(fill="x", pady=3, padx=5)
        self.edit_btn = create_nav_btn(side, "Edit", lambda: self.toggle_mode("EDIT"), bg="#2E7D32")
        self.edit_btn.pack(fill="x", pady=3, padx=5)
        self.remove_btn = create_nav_btn(side, "Remove Mix", lambda: self.toggle_mode("REMOVE"), bg="#6A1B1A")
        self.remove_btn.pack(fill="x", pady=3, padx=5)

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    def start_new_mixture(self):
        self.mode = "DISPENSE"
        self.swap_source = None
        self.controller.editing_mixture_name = None
        self.controller.temp_seasoning_spices = []
        self.controller.temp_seasoning_ratios = {}
        self.controller.show_frame("SeasoningSelectSpicesView")

    def toggle_mode(self, target_mode):
        self.swap_source = None
        if self.mode == target_mode:
            self.mode = "DISPENSE"
        else:
            self.mode = target_mode
        self.render_mixtures()

    def on_show(self):
        self.mode = "DISPENSE"
        self.swap_source = None
        self.controller.editing_mixture_name = None
        self.render_mixtures()

    def render_mixtures(self):
        for w in self.body.winfo_children():
            w.destroy()

        self.swap_btn.config(
            text="Cancel Swap" if self.mode == "SWAP" else "Swap Order",
            bg=ALERT_COLOR if self.mode == "SWAP" else "#37474F"
        )
        self.edit_btn.config(
            text="Cancel Edit" if self.mode == "EDIT" else "Edit",
            bg=ALERT_COLOR if self.mode == "EDIT" else "#2E7D32"
        )
        self.remove_btn.config(
            text="Cancel Remove" if self.mode == "REMOVE" else "Remove Mix",
            bg=ALERT_COLOR if self.mode == "REMOVE" else "#6A1B1A"
        )

        if self.mode == "SWAP":
            if not self.swap_source:
                header_text = "Step 1: Tap First Mixture to Swap"
            else:
                header_text = f"Step 2: Tap Second Mixture to Swap with '{self.swap_source}'"
            header_fg = "#FFD54F"
        elif self.mode == "EDIT":
            header_text = "Tap a Mixture to Edit"
            header_fg = "#81C784"
        elif self.mode == "REMOVE":
            header_text = "Tap a Mixture to Remove"
            header_fg = "#FF8A80"
        else:
            header_text = "Pre-Mixed Seasoning Blends"
            header_fg = TEXT_COLOR

        tk.Label(self.body, text=header_text, font=FONT_HEADER, bg=BG_COLOR, fg=header_fg).pack(anchor="w", pady=5)

        cards = tk.Frame(self.body, bg=BG_COLOR)
        cards.pack(fill="both", expand=True)

        row, col = 0, 0
        for name, recipe in self.controller.seasonings.items():
            ingredients = list(recipe.keys())
            missing = self.controller.get_missing_ingredients(name)

            ing_preview = ", ".join(ingredients[:3]) + ("..." if len(ingredients) > 3 else "")
            if self.mode == "SWAP":
                if name == self.swap_source:
                    status_line = "Selected (#1) — Tap another to swap"
                    fg_color = "#FFFFFF"
                    card_bg = ACCENT_COLOR
                else:
                    status_line = f"Tap to Swap ({ing_preview})"
                    fg_color = "#FFE082"
                    card_bg = "#2C2618"
            elif self.mode == "EDIT":
                status_line = f"Tap to Edit ({ing_preview})"
                fg_color = "#81C784"
                card_bg = "#1B3320"
            elif self.mode == "REMOVE":
                status_line = f"Tap to Remove ({ing_preview})"
                fg_color = "#FF8A80"
                card_bg = "#3A1818"
            else:
                card_bg = CARD_COLOR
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
                bg=card_bg,
                fg=fg_color,
                relief="ridge",
                wraplength=185,
                command=lambda s=name: self.on_mixture_clicked(s)
            )
            btn.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")
            cards.grid_columnconfigure(col, weight=1)
            cards.grid_rowconfigure(row, weight=1)
            col += 1
            if col > 2:
                col = 0
                row += 1

    def on_mixture_clicked(self, name):
        if self.mode == "SWAP":
            if not self.swap_source:
                self.swap_source = name
                self.render_mixtures()
                return

            if name == self.swap_source:
                self.swap_source = None
                self.render_mixtures()
                return

            keys = list(self.controller.seasonings.keys())
            i = keys.index(self.swap_source)
            j = keys.index(name)
            keys[i], keys[j] = keys[j], keys[i]

            self.controller.seasonings = {
                k: self.controller.seasonings[k] for k in keys
            }
            self.controller.save_config()

            self.swap_source = None
            self.mode = "DISPENSE"
            self.render_mixtures()
            return

        if self.mode == "EDIT":
            self.mode = "DISPENSE"
            self.swap_source = None
            recipe = self.controller.seasonings.get(name, {})
            self.controller.editing_mixture_name = name
            self.controller.temp_seasoning_spices = list(recipe.keys())
            self.controller.temp_seasoning_ratios = dict(recipe)
            self.controller.show_frame("SeasoningSelectSpicesView")
            return

        if self.mode == "REMOVE":
            confirm = messagebox.askyesno("Remove Mixture", f"Delete mixture '{name}'?")
            if confirm:
                self.controller.remove_mixture(name)
            self.mode = "DISPENSE"
            self.swap_source = None
            self.render_mixtures()
            return

        self.dispense_seasoning(name)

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
        self.header_lbl = tk.Label(top_bar, text="Select Spices for Blend", font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR)
        self.header_lbl.pack(side="left")

        self.tab_holder = tk.Frame(top_bar, bg=BG_COLOR)
        self.tab_holder.pack(side="right")

        self.cards = tk.Frame(self.body, bg=BG_COLOR)
        self.cards.pack(fill="both", expand=True, pady=5)

    def on_show(self):
        editing_name = getattr(self.controller, "editing_mixture_name", None)
        if editing_name:
            self.header_lbl.config(text=f"Edit Spices: {editing_name}")
            existing_spices = getattr(self.controller, "temp_seasoning_spices", [])
            matched = set()
            for ing in existing_spices:
                loaded_key = self.controller.get_loaded_spice_key(ing)
                matched.add(loaded_key if loaded_key else ing)
            self.selected_spices = matched
        else:
            self.header_lbl.config(text="Select Spices for Blend")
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

        labelled_spices = []
        for loc in range(1, SLOTS_PER_LEVEL + 1):
            name, _ = self.controller.get_spice_at(self.current_level, loc)
            if not is_empty_name(name):
                labelled_spices.append(name)

        for idx in range(SLOTS_PER_LEVEL):
            r = 0 if idx < 4 else 1
            c = idx % 4

            if idx < len(labelled_spices):
                name = labelled_spices[idx]
                is_sel = name in self.selected_spices
                btn = tk.Button(
                    self.cards, text=name, font=FONT_BTN,
                    bg=ACCENT_COLOR if is_sel else CARD_COLOR,
                    fg=TEXT_COLOR,
                    relief="groove", wraplength=130,
                    command=lambda n=name: self.toggle_selection(n)
                )
            else:
                btn = tk.Button(
                    self.cards, text="", font=FONT_BTN,
                    bg=BG_COLOR, fg=BG_COLOR, relief="flat", state="disabled"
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
        self.delete_btn = create_nav_btn(side, "Delete Mix", self.delete_current_blend, bg="#6A1B1A")

        self.body = tk.Frame(self, bg=BG_COLOR)
        self.body.pack(side="right", fill="both", expand=True, padx=10, pady=5)

    def on_show(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.sliders.clear()

        editing_name = getattr(self.controller, "editing_mixture_name", None)
        existing_ratios = getattr(self.controller, "temp_seasoning_ratios", {})

        if editing_name:
            self.name_var.set(editing_name)
            self.delete_btn.pack(fill="x", pady=6, padx=5)
        else:
            self.name_var.set("Custom Blend")
            self.delete_btn.pack_forget()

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

            matched_ratio = None
            for k, v in existing_ratios.items():
                if k.lower() == name.lower():
                    matched_ratio = float(v)
                    break

            if matched_ratio is not None and matched_ratio > 0:
                initial_val = max(1, min(10, int(round(matched_ratio * 10))))
            else:
                initial_val = 5

            scale.set(initial_val)
            scale.pack(side="left", fill="x", expand=True, padx=10)
            self.sliders[name] = scale

    def delete_current_blend(self):
        editing_name = getattr(self.controller, "editing_mixture_name", None)
        if not editing_name:
            return
        if messagebox.askyesno("Delete Mixture", f"Delete mixture '{editing_name}'?"):
            self.controller.remove_mixture(editing_name)
            self.controller.editing_mixture_name = None
            self.controller.show_frame("SeasoningsView")

    def save_blend(self):
        blend_name = self.name_var.get().strip()
        if not blend_name:
            messagebox.showwarning("Name Missing", "Please provide a name for the blend.")
            return

        editing_name = getattr(self.controller, "editing_mixture_name", None)

        if blend_name in self.controller.seasonings and blend_name != editing_name:
            if not messagebox.askyesno("Overwrite Mixture", f"A mixture named '{blend_name}' already exists. Overwrite it?"):
                return

        total_parts = sum(s.get() for s in self.sliders.values())
        ratios = {spice_name: round(slider.get() / total_parts, 4) for spice_name, slider in self.sliders.items()}

        if editing_name and editing_name in self.controller.seasonings:
            rebuilt = {}
            for k, v in self.controller.seasonings.items():
                if k == editing_name:
                    rebuilt[blend_name] = ratios
                elif k != blend_name:
                    rebuilt[k] = v
            self.controller.seasonings = rebuilt
            if self.controller.selected_item == editing_name and self.controller.selected_is_seasoning:
                self.controller.selected_item = blend_name
        else:
            self.controller.seasonings[blend_name] = ratios

        self.controller.editing_mixture_name = None
        self.controller.save_config()
        self.controller.show_frame("SeasoningsView")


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

        base_cal_ok = self.controller.is_sensor_calibrated("BASE")
        base_status = "Calibrated" if base_cal_ok else "UNCALIBRATED (Calibrate Main Cup in Settings!)"

        if not self.controller.selected_is_seasoning and item in self.controller.spices:
            d = self.controller.spices[item]
            self.loc_lbl.config(
                text=f"Slot: Level {d['level']}, Slot {d['location']} | Available: {d.get('weight', 0.0):.1f}g | Bottom Cup Sensor: {base_status}"
            )
        else:
            blend = self.controller.seasonings.get(item, {})
            ing_list = [f"{s_name} ({int(round(ratio * 100))}%)" for s_name, ratio in blend.items()]
            self.loc_lbl.config(
                text="Recipe: " + ", ".join(ing_list) + f"\nBottom Cup Sensor: {base_status}"
            )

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

    def _resolve_dispense_targets(self, target_grams):
        if spice_backend.HW_CONNECTED and not self.controller.is_sensor_calibrated("BASE"):
            raise RuntimeError("Main Dispensing Cup (BASE) sensor is not calibrated! Please calibrate it in Settings.")

        if not self.controller.selected_is_seasoning:
            spice_name = self.controller.selected_item
            loaded_key = self.controller.get_loaded_spice_key(spice_name)
            if not loaded_key:
                raise InsufficientSpiceError(f"Missing Ingredient: {spice_name} is not loaded on the rack.")

            avail_g = float(self.controller.spices[loaded_key].get("weight", 0.0))
            if avail_g <= 0.0:
                raise InsufficientSpiceError(f"'{loaded_key}' has 0.0g available.")
            if target_grams > avail_g:
                raise InsufficientSpiceError(
                    f"Requested {target_grams:.1f}g of '{loaded_key}', but only {avail_g:.1f}g is available."
                )

            return {loaded_key: round(target_grams, 2)}

        blend = self.controller.seasonings.get(self.controller.selected_item, {})
        missing_ingredients = []
        shortages = []
        resolved_targets = {}

        for ingredient_name, ratio in blend.items():
            needed = round(target_grams * float(ratio), 2)
            loaded_key = self.controller.get_loaded_spice_key(ingredient_name)
            if not loaded_key:
                missing_ingredients.append(ingredient_name)
            elif needed > 0:
                avail_g = float(self.controller.spices[loaded_key].get("weight", 0.0))
                if needed > avail_g:
                    shortages.append(f"{loaded_key}: need {needed:.1f}g, only {avail_g:.1f}g available")
                else:
                    resolved_targets[loaded_key] = needed

        if missing_ingredients:
            raise InsufficientSpiceError(f"Missing Ingredient(s): {', '.join(missing_ingredients)}")

        if shortages:
            raise InsufficientSpiceError("Insufficient spice for mixture:\n• " + "\n• ".join(shortages))

        if not resolved_targets:
            raise ValueError("Blend has no valid ingredient targets.")

        return resolved_targets

    def verify_and_dispense(self):
        if self.verifying:
            return
        self.verifying = True
        self.error_lbl.config(text="")
        self.dispense_btn.config(state="disabled", text="PREPARING...")
        target_grams = self.grams

        def _verify_worker():
            try:
                targets = self._resolve_dispense_targets(target_grams)
            except InsufficientSpiceError as exc:
                self.after(0, lambda err=str(exc): self._finish_verify(error=err, show_popup=True))
            except Exception as exc:
                self.after(0, lambda err=str(exc): self._finish_verify(error=err, show_popup=False))
            else:
                self.after(0, lambda t=targets: self._finish_verify(targets=t))

        threading.Thread(target=_verify_worker, daemon=True).start()

    def _finish_verify(self, targets=None, error=None, show_popup=False):
        self.verifying = False
        self.dispense_btn.config(state="normal", text="DISPENSE")
        if error:
            self.error_lbl.config(text=error)
            if show_popup:
                messagebox.showerror("Insufficient Spice", error)
            return
        self.controller.active_dispense_targets = targets
        self.controller.show_frame("DispensingProgressView")


class DispensingProgressView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.bars = {}
        self.progress_state = {}
        self.active_spice = None
        self.current_cup_g = 0.0
        self.cancel_requested = False
        self.dispense_running = False
        self.ui_job = None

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
        self.dispense_running = True
        self.active_spice = None
        self.current_cup_g = 0.0
        stepperMotor.clear_stop()
        self.cancel_btn.config(state="normal", text="CANCEL DISPENSING (STOP MOTORS)")

        if self.ui_job:
            self.after_cancel(self.ui_job)
            self.ui_job = None

        for w in self.bar_container.winfo_children():
            w.destroy()
        self.bars.clear()
        self.progress_state.clear()

        queue_keys = list(self.controller.active_dispense_targets.keys())

        for spice_name in queue_keys:
            data = self.controller.spices[spice_name]
            lvl, loc = data["level"], data["location"]
            needed = float(self.controller.active_dispense_targets[spice_name])

            col = tk.Frame(self.bar_container, bg=CARD_COLOR, padx=6, pady=6)
            col.pack(side="left", fill="both", expand=True, padx=4)

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=60, height=200)
            canvas.pack(fill="both", expand=True, pady=4)

            lbl_text = f"{spice_name}\nL{lvl} - Slot {loc}\n(0.0 / {needed:.1f}g)"
            name_lbl = tk.Label(col, text=lbl_text, font=("Helvetica", 10, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=110)
            name_lbl.pack(side="bottom")

            self.bars[spice_name] = {
                "canvas": canvas,
                "label": name_lbl,
                "level": lvl,
                "location": loc,
                "target": needed
            }
            self.progress_state[spice_name] = {
                "dispensed": 0.0,
                "pct": 0.0,
                "status": "pending"
            }

        self.update_idletasks()
        for spice_name in queue_keys:
            self.draw_progress(spice_name)

        self._ui_refresh_loop()
        threading.Thread(target=self._dispense_worker, args=(queue_keys,), daemon=True).start()

    def draw_progress(self, spice_name):
        bar = self.bars.get(spice_name)
        state = self.progress_state.get(spice_name)
        if not bar or not state:
            return

        canvas = bar["canvas"]
        canvas.delete("all")

        h = canvas.winfo_height()
        w = canvas.winfo_width()
        if h <= 1:
            h = 200
        if w <= 1:
            w = 100

        pct = max(0.0, min(100.0, state["pct"]))
        if state["status"] == "done":
            color = SUCCESS_COLOR
        elif state["status"] == "active":
            color = ACCENT_COLOR
        else:
            color = "#444444"

        fill_h = int(h * (pct / 100.0))
        if fill_h > 0:
            canvas.create_rectangle(0, h - fill_h, w, h, fill=color, outline="")

        canvas.create_text(
            w // 2, h // 2,
            text=f"{int(round(pct))}%",
            fill="white",
            font=FONT_SUBHEADER
        )

        bar["label"].config(
            text=f"{spice_name}\nL{bar['level']} - Slot {bar['location']}\n({state['dispensed']:.1f} / {bar['target']:.1f}g)"
        )

    def _ui_refresh_loop(self):
        if self.cancel_requested:
            return

        for spice_name in self.bars:
            self.draw_progress(spice_name)

        if self.active_spice and self.active_spice in self.bars:
            bar = self.bars[self.active_spice]
            st = self.progress_state[self.active_spice]
            lvl, loc = bar["level"], bar["location"]
            self.status_title.config(
                text=f"Dispensing {self.active_spice}: {st['dispensed']:.1f}g / {bar['target']:.1f}g"
            )
            self.hw_subtitle.config(
                text=f"Bottom Cup: {self.current_cup_g:.1f}g | Level {lvl} Token | MUX Slot {loc} (Binary {loc-1:03b})"
            )

        if self.dispense_running:
            self.ui_job = self.after(80, self._ui_refresh_loop)

    def _dispense_worker(self, queue_keys):
        try:
            cup_tare_g = 0.0
            if spice_backend.HW_CONNECTED:
                samples = []
                for _ in range(5):
                    val = self.controller.read_base_cup_unclamped_grams(readings=1)
                    if val is not None:
                        samples.append(val)
                    if len(samples) >= 3:
                        break
                    time.sleep(0.04)
                if samples:
                    samples.sort()
                    cup_tare_g = samples[len(samples) // 2]

            self.current_cup_g = cup_tare_g
            cumulative_dispensed_prior = 0.0

            for idx, spice_name in enumerate(queue_keys):
                if self.cancel_requested:
                    break

                target_g = float(self.controller.active_dispense_targets[spice_name])
                data = self.controller.spices[spice_name]
                lvl, loc = data["level"], data["location"]
                initial_canister_weight = data.get("weight", 0.0)

                self.active_spice = spice_name
                self.progress_state[spice_name]["status"] = "active"

                stepperMotor.stop_motor()
                spice_backend.set_rumble(False)
                time.sleep(0.08)

                spice_backend.select_hardware_slot(lvl, loc)
                time.sleep(0.45 if spice_backend.HW_CONNECTED else 0.05)

                spice_start_cup_g = cup_tare_g + cumulative_dispensed_prior
                if spice_backend.HW_CONNECTED:
                    settled_val = self.controller.read_base_cup_unclamped_grams(readings=2)
                    if settled_val is not None:
                        spice_start_cup_g = settled_val
                        self.current_cup_g = settled_val

                dispensed_g = 0.0

                stepperMotor.clear_stop()
                spice_backend.set_rumble(True)
                stepperMotor.start_continuous(delay=0.0012)

                try:
                    while not self.cancel_requested:
                        if spice_backend.HW_CONNECTED:
                            reading = self.controller.read_base_cup_unclamped_grams(readings=1)
                            if reading is None:
                                time.sleep(0.02)
                                continue

                            self.current_cup_g = reading
                            delta_g = round(reading - spice_start_cup_g, 2)

                            if delta_g > (target_g + 25.0):
                                continue

                            if delta_g > dispensed_g:
                                dispensed_g = delta_g
                                data["weight"] = max(0.0, round(initial_canister_weight - dispensed_g, 2))
                        else:
                            time.sleep(0.1)
                            step_g = min(0.25, target_g - dispensed_g)
                            dispensed_g = round(dispensed_g + step_g, 2)
                            self.current_cup_g = round(spice_start_cup_g + dispensed_g, 2)
                            data["weight"] = max(0.0, round(initial_canister_weight - dispensed_g, 2))

                        pct = min(100.0, (dispensed_g / target_g) * 100.0) if target_g > 0 else 100.0
                        self.progress_state[spice_name]["dispensed"] = min(dispensed_g, target_g)
                        self.progress_state[spice_name]["pct"] = pct

                        if dispensed_g >= (target_g - 0.03):
                            break
                finally:
                    stepperMotor.stop_motor()
                    spice_backend.set_rumble(False)
                    time.sleep(0.05)

                if not self.cancel_requested:
                    # Re-assert level token and DEMUX bits while keeping SCK intact before backspinning
                    spice_backend.select_hardware_slot(lvl, loc, reset_sck=False)
                    time.sleep(0.03)
                    spice_backend.release_gear_tension(steps=250, delay=0.0012)

                    cumulative_dispensed_prior += target_g
                    self.progress_state[spice_name]["dispensed"] = target_g
                    self.progress_state[spice_name]["pct"] = 100.0
                    self.progress_state[spice_name]["status"] = "done"

                if not self.cancel_requested and idx < len(queue_keys) - 1:
                    time.sleep(0.3)

        except Exception as e:
            print(f"Error in _dispense_worker: {e}")
        finally:
            self.dispense_running = False
            spice_backend.stop_dispensing_hardware()
            self.controller.save_config()

            if not self.cancel_requested:
                self.after(0, self.complete_dispense)

    def cancel_dispense(self):
        if self.cancel_requested:
            return
        self.cancel_requested = True
        self.dispense_running = False
        if self.ui_job:
            self.after_cancel(self.ui_job)
            self.ui_job = None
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
        if self.ui_job:
            self.after_cancel(self.ui_job)
            self.ui_job = None
        for spice_name in self.bars:
            self.draw_progress(spice_name)
        self.update_idletasks()
        self.status_title.config(text="Dispense Complete!")
        messagebox.showinfo("Success", "Target weight reached on bottom cup! All spices dispensed.")
        self.controller.show_frame("HomeView")


class CapacityView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.current_level = 1
        self.polling_active = False
        self.ui_job = None
        self.worker_thread = None
        self.slot_widgets = {}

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

        self._build_rack_columns()

    def _build_rack_columns(self):
        for w in self.rack.winfo_children():
            w.destroy()
        self.slot_widgets.clear()

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            col = tk.Frame(self.rack, bg=CARD_COLOR, padx=3, pady=5)
            col.pack(side="left", fill="both", expand=True, padx=2)

            tk.Label(col, text=f"S{loc}", font=("Helvetica", 9, "bold"), bg=CARD_COLOR, fg=ACCENT_COLOR).pack()

            canvas = tk.Canvas(col, bg="#262626", highlightthickness=0, width=42, height=170)
            canvas.pack(fill="both", expand=True, pady=4)
            bar_id = canvas.create_rectangle(0, 170, 42, 170, fill=SUCCESS_COLOR, outline="")

            info_lbl = tk.Label(col, text="", font=("Helvetica", 8), bg=CARD_COLOR, fg=TEXT_MUTED)
            info_lbl.pack()

            name_lbl = tk.Label(col, text="", font=("Helvetica", 8, "bold"), bg=CARD_COLOR, fg=TEXT_COLOR, wraplength=62)
            name_lbl.pack(side="bottom")

            self.slot_widgets[loc] = {
                "canvas": canvas,
                "bar_id": bar_id,
                "info_lbl": info_lbl,
                "name_lbl": name_lbl
            }

    def on_show(self):
        self.polling_active = True
        self.switch_level(self.current_level)
        if self.worker_thread is None or not self.worker_thread.is_alive():
            self.worker_thread = threading.Thread(target=self._poll_worker, daemon=True)
            self.worker_thread.start()
        if self.ui_job:
            self.after_cancel(self.ui_job)
        self._schedule_ui_refresh()

    def on_hide(self):
        self.polling_active = False
        if self.ui_job:
            self.after_cancel(self.ui_job)
            self.ui_job = None

    def _poll_worker(self):
        while self.polling_active:
            lvl = self.current_level
            self.controller.poll_active_level_once(
                lvl,
                stop_check=lambda: (not self.polling_active or self.current_level != lvl),
                on_slot_updated=self._update_rack_in_place
            )
            for _ in range(10):
                if not self.polling_active:
                    break
                time.sleep(0.1)

    def _schedule_ui_refresh(self):
        if not self.polling_active:
            return
        self._update_rack_in_place()
        self.ui_job = self.after(1000, self._schedule_ui_refresh)

    def switch_level(self, level):
        self.current_level = level
        for w in self.tab_holder.winfo_children():
            w.destroy()
        create_level_tabs(self.tab_holder, self.current_level, self.switch_level).pack()
        self.update_idletasks()
        self._update_rack_in_place()

    def _update_rack_in_place(self):
        if not self.polling_active:
            return

        for loc in range(1, SLOTS_PER_LEVEL + 1):
            w_dict = self.slot_widgets.get(loc)
            if not w_dict:
                continue

            name, data = self.controller.get_spice_at(self.current_level, loc)
            empty = is_empty_name(name)
            s_key = slot_sensor_key(self.current_level, loc)
            is_cal = self.controller.is_sensor_calibrated(s_key)

            weight = 0.0 if (empty or not is_cal) else float(data.get("weight", 0.0))
            pct = 0.0 if (empty or not is_cal) else min(100.0, (weight / self.controller.max_capacity) * 100.0)

            canvas = w_dict["canvas"]
            bar_id = w_dict["bar_id"]
            h = canvas.winfo_height()
            w = canvas.winfo_width()
            if h <= 1:
                h = 170
            if w <= 1:
                w = 60

            bar_color = "#333333" if (empty or not is_cal) else (ALERT_COLOR if pct < 20 else SUCCESS_COLOR)
            fill_h = int(h * (pct / 100.0))

            canvas.coords(bar_id, 0, h - fill_h, w, h)
            canvas.itemconfig(bar_id, fill=bar_color)

            if empty:
                info_text = "0g\n(EMPTY)"
            elif not is_cal:
                info_text = "0.0g\n(Uncal)"
            else:
                info_text = f"{weight:.1f}g\n({pct:.0f}%)"

            display_name = "EMPTY" if empty else name
            w_dict["info_lbl"].config(text=info_text)
            w_dict["name_lbl"].config(text=display_name)

    def on_refresh_sensors(self):
        self.refresh_btn.config(state="disabled", text="Polling...")
        self.controller.refresh_level_weights_async(
            self.current_level,
            on_complete=lambda: (
                self.controller.save_config(),
                self.refresh_btn.config(state="normal", text="Refresh Sensors"),
                self._update_rack_in_place()
            )
        )


class MotorPurgeModal(tk.Frame):
    def __init__(self, parent, controller):
        root = parent.winfo_toplevel()
        super().__init__(root, bg="#000000")
        self.parent = parent
        self.controller = controller

        self.selected_level = 1
        self.selected_slot = 1
        self.is_running = False
        self.cancel_requested = False
        self.use_rumble_var = tk.BooleanVar(value=True)

        self.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.tkraise()

        top_bar = tk.Frame(self, bg="#1A1A1A", padx=12, pady=8)
        top_bar.pack(fill="x", padx=10, pady=(10, 4))

        tk.Label(
            top_bar, text="Purge / Clean Motors (Flip-Flop + DEMUX Control)",
            font=FONT_SUBHEADER, bg="#1A1A1A", fg=ACCENT_COLOR
        ).pack(side="left")

        self.close_btn = tk.Button(
            top_bar, text="Close", font=FONT_BTN, bg="#455A64", fg="white",
            relief="flat", width=8, command=self.close_modal
        )
        self.close_btn.pack(side="right")

        body = tk.Frame(self, bg=CARD_COLOR, bd=2, relief="ridge", padx=12, pady=8)
        body.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        lvl_row = tk.Frame(body, bg=CARD_COLOR)
        lvl_row.pack(fill="x", pady=4)
        tk.Label(
            lvl_row, text="Flip-Flop Level:", font=FONT_BTN,
            bg=CARD_COLOR, fg=TEXT_MUTED, width=14, anchor="w"
        ).pack(side="left")

        self.lvl_btns = {}
        for lvl in range(1, NUM_LEVELS + 1):
            b = tk.Button(
                lvl_row, text=f"Level {lvl}", font=FONT_BTN, relief="flat", pady=5,
                command=lambda l=lvl: self.select_target(l, self.selected_slot)
            )
            b.pack(side="left", padx=4, expand=True, fill="x")
            self.lvl_btns[lvl] = b

        slot_row = tk.Frame(body, bg=CARD_COLOR)
        slot_row.pack(fill="x", pady=4)
        tk.Label(
            slot_row, text="DEMUX Slot:", font=FONT_BTN,
            bg=CARD_COLOR, fg=TEXT_MUTED, width=14, anchor="w"
        ).pack(side="left")

        self.slot_btns = {}
        for s in range(1, SLOTS_PER_LEVEL + 1):
            b = tk.Button(
                slot_row, text=f"S{s}", font=FONT_BTN, relief="flat", pady=5,
                command=lambda loc=s: self.select_target(self.selected_level, loc)
            )
            b.pack(side="left", padx=2, expand=True, fill="x")
            self.slot_btns[s] = b

        info_box = tk.Frame(body, bg="#161616", padx=10, pady=8)
        info_box.pack(fill="x", pady=6)

        self.target_info_lbl = tk.Label(
            info_box, text="", font=FONT_SUBHEADER, bg="#161616", fg=TEXT_COLOR, anchor="w"
        )
        self.target_info_lbl.pack(fill="x")

        self.hw_route_lbl = tk.Label(
            info_box, text="", font=FONT_BODY, bg="#161616", fg=TEXT_MUTED, anchor="w"
        )
        self.hw_route_lbl.pack(fill="x", pady=(2, 0))

        opt_row = tk.Frame(body, bg=CARD_COLOR)
        opt_row.pack(fill="x", pady=2)
        tk.Checkbutton(
            opt_row, text="Activate Rumble Agitator (GPIO 21) during purge",
            variable=self.use_rumble_var, font=FONT_BTN,
            bg=CARD_COLOR, fg=TEXT_COLOR, selectcolor="#2A2A2A",
            activebackground=CARD_COLOR, activeforeground=ACCENT_COLOR
        ).pack(side="left")

        actions_grid = tk.Frame(body, bg=CARD_COLOR)
        actions_grid.pack(fill="both", expand=True, pady=6)

        self.spin_1rev_btn = tk.Button(
            actions_grid, text="Purge Selected Slot\n(1 Rev / 4096 Steps)",
            font=FONT_BTN, bg=ACCENT_COLOR, fg="white", relief="flat",
            command=lambda: self.start_single_slot_purge(steps=4096)
        )
        self.spin_1rev_btn.grid(row=0, column=0, padx=5, pady=4, sticky="nsew")

        self.spin_continuous_btn = tk.Button(
            actions_grid, text="Continuous Purge Selected\n(Run Until Stopped)",
            font=FONT_BTN, bg="#2E7D32", fg="white", relief="flat",
            command=self.start_continuous_slot_purge
        )
        self.spin_continuous_btn.grid(row=0, column=1, padx=5, pady=4, sticky="nsew")

        self.purge_active_btn = tk.Button(
            actions_grid, text="Purge All Active Spices\n(1 Rev Each Sequentially)",
            font=FONT_BTN, bg="#37474F", fg="white", relief="flat",
            command=lambda: self.start_sequential_purge(only_active=True)
        )
        self.purge_active_btn.grid(row=1, column=0, padx=5, pady=4, sticky="nsew")

        self.purge_level_btn = tk.Button(
            actions_grid, text="Purge Entire Selected Level\n(Slots 1–8 Sequentially)",
            font=FONT_BTN, bg="#37474F", fg="white", relief="flat",
            command=lambda: self.start_sequential_purge(only_active=False, single_level=self.selected_level)
        )
        self.purge_level_btn.grid(row=1, column=1, padx=5, pady=4, sticky="nsew")

        actions_grid.grid_columnconfigure(0, weight=1)
        actions_grid.grid_columnconfigure(1, weight=1)
        actions_grid.grid_rowconfigure(0, weight=1)
        actions_grid.grid_rowconfigure(1, weight=1)

        self.stop_btn = tk.Button(
            body, text="STOP MOTOR & CLEAR FLIP-FLOPS", font=FONT_BTN,
            bg=ALERT_COLOR, fg="white", relief="flat", height=2,
            state="disabled", command=self.stop_purge
        )
        self.stop_btn.pack(fill="x", pady=(4, 0))

        self.select_target(1, 1)

    def select_target(self, level, slot):
        if self.is_running:
            return
        self.selected_level = level
        self.selected_slot = slot

        for l, btn in self.lvl_btns.items():
            btn.config(bg=ACCENT_COLOR if l == level else "#2A2A2A", fg="white")

        for s, btn in self.slot_btns.items():
            name, _ = self.controller.get_spice_at(level, s)
            has_spice = not is_empty_name(name)
            if s == slot:
                bg = ACCENT_COLOR
            elif has_spice:
                bg = "#37474F"
            else:
                bg = "#2A2A2A"
            btn.config(bg=bg, fg="white")

        name, _ = self.controller.get_spice_at(level, slot)
        disp_name = "EMPTY" if is_empty_name(name) else name
        demux_bits = f"{slot - 1:03b}"

        self.target_info_lbl.config(
            text=f"Selected Target: Level {level}, Slot {slot} ({disp_name})"
        )
        self.hw_route_lbl.config(
            text=f"Flip-Flop Shift: {level} Pulse(s) | DEMUX (B2 B1 B0): {demux_bits}"
        )
        self.purge_level_btn.config(
            text=f"Purge All on Level {level}\n(Slots 1–8 Sequentially)"
        )

    def _set_running_ui(self, running):
        self.is_running = running
        btn_state = "disabled" if running else "normal"
        self.spin_1rev_btn.config(state=btn_state)
        self.spin_continuous_btn.config(state=btn_state)
        self.purge_active_btn.config(state=btn_state)
        self.purge_level_btn.config(state=btn_state)
        self.close_btn.config(state=btn_state)
        self.stop_btn.config(state="normal" if running else "disabled")

    def start_single_slot_purge(self, steps=4096):
        if self.is_running:
            return
        self.cancel_requested = False
        self._set_running_ui(True)
        lvl = self.selected_level
        loc = self.selected_slot
        use_rumble = self.use_rumble_var.get()
        demux_bits = f"{loc - 1:03b}"

        self.target_info_lbl.config(
            text=f"Purging Level {lvl}, Slot {loc} (1 Revolution)...", fg=ACCENT_COLOR
        )
        self.hw_route_lbl.config(
            text=f"Active Route -> Flip-Flop: Level {lvl} | DEMUX: {demux_bits} | Rumble: {'ON' if use_rumble else 'OFF'}"
        )

        def _worker():
            try:
                stepperMotor.clear_stop()
                spice_backend.select_hardware_slot(lvl, loc)
                time.sleep(0.05)
                if use_rumble:
                    spice_backend.set_rumble(True)
                stepperMotor.rotate_motor(steps, delay=0.0012)
                time.sleep(0.05)
                spice_backend.select_hardware_slot(lvl, loc, reset_sck=False)
                time.sleep(0.03)
                spice_backend.release_gear_tension(steps=250, delay=0.0012)
            finally:
                spice_backend.stop_dispensing_hardware()
                self.after(0, self._on_purge_finished)

        threading.Thread(target=_worker, daemon=True).start()

    def start_continuous_slot_purge(self):
        if self.is_running:
            return
        self.cancel_requested = False
        self._set_running_ui(True)
        lvl = self.selected_level
        loc = self.selected_slot
        use_rumble = self.use_rumble_var.get()
        demux_bits = f"{loc - 1:03b}"

        self.target_info_lbl.config(
            text=f"Continuous Purge Running on Level {lvl}, Slot {loc}...", fg=SUCCESS_COLOR
        )
        self.hw_route_lbl.config(
            text=f"Active Route -> Flip-Flop: Level {lvl} | DEMUX: {demux_bits} | Tap STOP below when done"
        )

        def _worker():
            stepperMotor.clear_stop()
            spice_backend.select_hardware_slot(lvl, loc)
            time.sleep(0.05)
            if use_rumble:
                spice_backend.set_rumble(True)
            stepperMotor.start_continuous(delay=0.0012)

        threading.Thread(target=_worker, daemon=True).start()

    def start_sequential_purge(self, only_active=True, single_level=None):
        if self.is_running:
            return

        slots_to_purge = []
        levels = [single_level] if single_level else range(1, NUM_LEVELS + 1)
        for lvl in levels:
            for loc in range(1, SLOTS_PER_LEVEL + 1):
                name, _ = self.controller.get_spice_at(lvl, loc)
                if not only_active or not is_empty_name(name):
                    slots_to_purge.append((lvl, loc, "EMPTY" if is_empty_name(name) else name))

        if not slots_to_purge:
            messagebox.showinfo("No Active Spices", "No active spices found to purge.")
            return

        self.cancel_requested = False
        self._set_running_ui(True)
        use_rumble = self.use_rumble_var.get()

        def _seq_worker():
            try:
                for idx, (lvl, loc, disp_name) in enumerate(slots_to_purge, start=1):
                    if self.cancel_requested:
                        break
                    demux_bits = f"{loc - 1:03b}"
                    self.after(0, lambda l=lvl, s=loc, n=disp_name, i=idx, tot=len(slots_to_purge), b=demux_bits: (
                        self.target_info_lbl.config(
                            text=f"Purging [{i}/{tot}]: Level {l}, Slot {s} ({n})", fg=ACCENT_COLOR
                        ),
                        self.hw_route_lbl.config(
                            text=f"Flip-Flop Token: Level {l} | DEMUX (B2 B1 B0): {b}"
                        )
                    ))
                    stepperMotor.clear_stop()
                    spice_backend.select_hardware_slot(lvl, loc)
                    time.sleep(0.06)
                    if use_rumble:
                        spice_backend.set_rumble(True)
                    stepperMotor.rotate_motor(4096, delay=0.0012)
                    spice_backend.set_rumble(False)
                    time.sleep(0.05)
                    spice_backend.select_hardware_slot(lvl, loc, reset_sck=False)
                    time.sleep(0.03)
                    spice_backend.release_gear_tension(steps=250, delay=0.0012)
                    time.sleep(0.15)
            finally:
                spice_backend.stop_dispensing_hardware()
                self.after(0, self._on_purge_finished)

        threading.Thread(target=_seq_worker, daemon=True).start()

    def stop_purge(self):
        self.cancel_requested = True
        self.stop_btn.config(state="disabled", text="STOPPING...")

        def _stop_worker():
            spice_backend.stop_dispensing_hardware()
            self.after(0, self._on_purge_finished)

        threading.Thread(target=_stop_worker, daemon=True).start()

    def _on_purge_finished(self):
        self.stop_btn.config(text="STOP MOTOR & CLEAR FLIP-FLOPS")
        self._set_running_ui(False)
        self.target_info_lbl.config(fg=TEXT_COLOR)
        self.select_target(self.selected_level, self.selected_slot)

    def close_modal(self):
        if self.is_running:
            return
        spice_backend.stop_dispensing_hardware()
        self.place_forget()
        self.destroy()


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

        tk.Label(
            body, text="Machine Diagnostics & Maintenance",
            font=FONT_HEADER, bg=BG_COLOR, fg=TEXT_COLOR
        ).pack(anchor="w", pady=4)

        grid = tk.Frame(body, bg=BG_COLOR)
        grid.pack(fill="both", expand=True, pady=6)
        grid.grid_propagate(False)

        tk.Button(
            grid,
            text="Re-run Setup & Calibration Wizard\n(Main Cup + 3 Levels x 8 Slots)",
            font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR, width=28, height=2,
            command=lambda: controller.show_frame("InitialSetupView")
        ).grid(row=0, column=0, padx=8, pady=6, sticky="nsew")

        self.refresh_all_btn = tk.Button(
            grid,
            text="Refresh All Canister Weights\n(Pull Live from Sensors)",
            font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, width=28, height=2,
            command=self.handle_refresh_weights
        )
        self.refresh_all_btn.grid(row=0, column=1, padx=8, pady=6, sticky="nsew")

        tk.Button(
            grid,
            text="Purge / Clean Motors\n(Flip-Flop + DEMUX Selector)",
            font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, width=28, height=2,
            command=self.open_motor_purge_modal
        ).grid(row=1, column=0, padx=8, pady=6, sticky="nsew")

        tk.Button(
            grid,
            text="System Info (Pi Diagnostics)",
            font=FONT_BTN, bg=CARD_COLOR, fg=TEXT_COLOR, width=28, height=2,
            command=lambda: messagebox.showinfo(
                "Diagnostics",
                f"Config File: {spice_backend.CONFIG_FILE}\n"
                f"Architecture: {NUM_LEVELS} Levels x {SLOTS_PER_LEVEL} Slots\n"
                f"Canister MUX DT: GPIO {spice_backend.MUX_DT_PIN} | Main Cup DT: GPIO {spice_backend.BASE_DT_PIN}\n"
                f"Shared SCK: GPIO {spice_backend.SCK_PIN} | Rumble: GPIO {spice_backend.RUMBLE}\n"
                f"Motor Mode: {stepperMotor.get_motor_mode()}\n"
                f"Hardware Connected: {spice_backend.HW_CONNECTED}"
            )
        ).grid(row=1, column=1, padx=8, pady=6, sticky="nsew")

        tk.Button(
            grid,
            text="Read & Calibrate Weight Sensors\n(Main Cup / Canister MUX)",
            font=FONT_BTN, bg=CARD_COLOR, fg=ACCENT_COLOR, width=28, height=2,
            command=lambda: controller.show_frame("LoadCellDebugView")
        ).grid(row=2, column=0, padx=8, pady=6, sticky="nsew")

        self.motor_mode_btn = tk.Button(
            grid,
            text="Change motor mode\nMode: COUNTERCLOCKWISE",
            font=FONT_BTN,
            bg=CARD_COLOR,
            fg=TEXT_COLOR,
            width=28,
            height=2,
            command=self.cycle_stepper_mode
        )
        self.motor_mode_btn.grid(row=2, column=1, padx=8, pady=6, sticky="nsew")

        self.rumble_btn = tk.Button(
            grid,
            text="Rumble Motor (GPIO 21): OFF\n(Tap to Activate)",
            font=FONT_BTN,
            bg=CARD_COLOR,
            fg=TEXT_COLOR,
            width=28,
            height=2,
            command=self.toggle_rumble_motor
        )
        self.rumble_btn.grid(row=3, column=0, columnspan=2, padx=8, pady=6, sticky="nsew")

        grid.grid_columnconfigure(0, weight=1, uniform="settings_col")
        grid.grid_columnconfigure(1, weight=1, uniform="settings_col")
        for r in range(4):
            grid.grid_rowconfigure(r, weight=1, uniform="settings_row")

    def on_show(self):
        self.update_rumble_btn_ui()
        self.update_motor_mode_btn_ui()

    def go_home(self):
        spice_backend.set_rumble(False)
        self.update_rumble_btn_ui()
        self.controller.show_frame("HomeView")

    def cycle_stepper_mode(self):
        stepperMotor.cycle_motor_mode()
        self.update_motor_mode_btn_ui()
        self.controller.save_config()

    def update_motor_mode_btn_ui(self):
        mode = stepperMotor.get_motor_mode()
        self.motor_mode_btn.config(
            text=f"Change motor mode\nMode: {mode}"
        )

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
                self.refresh_all_btn.config(
                    state="normal",
                    text="Refresh All Canister Weights\n(Pull Live from Sensors)"
                ),
                messagebox.showinfo(
                    "Sensors Polled",
                    "All canister weights refreshed from calibrated sensors (uncalibrated sensors set to 0.0g)."
                )
            )
        )

    def open_motor_purge_modal(self):
        spice_backend.set_rumble(False)
        self.update_rumble_btn_ui()
        MotorPurgeModal(self, self.controller)


class LoadCellDebugView(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG_COLOR)
        self.controller = controller
        self.update_job = None
        self.polling_active = False
        self.worker_thread = None
        self.last_raw_val = 0.0

        self.sensor_mode = "BASE"
        self.selected_level = 1
        self.selected_slot = 1
        self.route_dirty = True
        self.pending_action = None
        self.known_weight_var = tk.StringVar(value="")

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

        self.canvas = tk.Canvas(readout_card, bg="#262626", highlightthickness=0, width=560, height=20)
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

        self.status_banner = tk.Label(
            cal_card, text="Ready — Select a sensor above to read, zero, or calibrate.",
            font=FONT_BODY, bg=CARD_COLOR, fg=TEXT_MUTED, anchor="w"
        )
        self.status_banner.pack(fill="x", pady=(4, 0))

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
        if self.update_job:
            self.after_cancel(self.update_job)
            self.update_job = None

        self.pending_action = None
        self.tare_btn.config(state="normal", text="1. Zero / Tare (Empty)")
        self.cal_btn.config(state="normal", text="2. Calibrate Known Weight")
        self.status_banner.config(text="Ready — Select a sensor above to read, zero, or calibrate.", fg=TEXT_MUTED)

        self.set_sensor_mode(self.sensor_mode)
        self.polling_active = True
        if self.worker_thread is None or not self.worker_thread.is_alive():
            self.worker_thread = threading.Thread(target=self._debug_poll_worker, daemon=True)
            self.worker_thread.start()
        self.update_sensor_ui()

    def _apply_route_if_needed(self):
        if self.route_dirty:
            self.route_dirty = False
            if self.sensor_mode == "BASE":
                spice_backend.deactivate_hardware_slots()
            else:
                spice_backend.select_hardware_slot(self.selected_level, self.selected_slot)
                time.sleep(0.04)

    def _debug_poll_worker(self):
        while self.polling_active:
            try:
                self._apply_route_if_needed()

                action = self.pending_action
                if action is not None:
                    self.pending_action = None
                    kind = action[0]
                    if kind == "TARE":
                        _, s_key, dt_pin = action
                        raw_zero = spice_backend.get_average(readings=3, dt_pin=dt_pin)
                        self.last_raw_val = raw_zero
                        self.after(0, lambda k=s_key, r=raw_zero: self._finish_tare(k, r))
                    elif kind == "CAL":
                        _, s_key, dt_pin, known_g = action
                        raw_loaded = spice_backend.get_average(readings=3, dt_pin=dt_pin)
                        self.last_raw_val = raw_loaded
                        self.after(0, lambda k=s_key, g=known_g, r=raw_loaded: self._finish_calibrate(k, g, r))
                    continue

                dt_pin = self.get_active_dt_pin()
                self.last_raw_val = spice_backend.get_average(readings=2, dt_pin=dt_pin)
            except Exception as e:
                print(f"Sensor debug poll error: {e}")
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
        if self.pending_action is not None:
            return
        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()
        self.tare_btn.config(state="disabled", text="Zeroing...")
        self.status_banner.config(text=f"Zeroing {sensor_key}...", fg=ACCENT_COLOR)
        self.pending_action = ("TARE", sensor_key, dt_pin)

    def _finish_tare(self, sensor_key, raw_zero):
        self.tare_btn.config(state="normal", text="1. Zero / Tare (Empty)")
        cal = self.controller.get_sensor_calibration(sensor_key)
        cal["offset"] = float(raw_zero)
        self.controller.save_config()
        self.status_banner.config(
            text=f"✓ '{sensor_key}' zeroed! Offset saved: {raw_zero:,.0f}. Place weight & tap Calibrate.",
            fg=SUCCESS_COLOR
        )

    def calibrate_with_known_weight(self):
        if self.pending_action is not None:
            return
        raw_str = self.known_weight_var.get().strip()
        try:
            known_grams = float(int(round(float(raw_str))))
            if known_grams <= 0:
                raise ValueError
            self.known_weight_var.set(str(int(known_grams)))
        except ValueError:
            self.status_banner.config(
                text="⚠ Invalid weight: Enter a positive whole gram value.",
                fg=ALERT_COLOR
            )
            return

        sensor_key = self.get_active_sensor_key()
        dt_pin = self.get_active_dt_pin()
        self.cal_btn.config(state="disabled", text="Calibrating...")
        self.status_banner.config(text=f"Calibrating {sensor_key} with {int(known_grams)}g...", fg=ACCENT_COLOR)
        self.pending_action = ("CAL", sensor_key, dt_pin, known_grams)

    def _finish_calibrate(self, sensor_key, known_grams, raw_loaded):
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
                self.status_banner.config(
                    text=f"✓ [Sim Mode] '{sensor_key}' calibrated to {int(known_grams)}g.",
                    fg=SUCCESS_COLOR
                )
                return

            self.status_banner.config(
                text=f"⚠ No sensor change ({raw_loaded:,.0f} == offset {offset:,.0f}). Zero empty sensor first!",
                fg=ALERT_COLOR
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
        self.status_banner.config(
            text=f"✓ '{sensor_key}' calibrated to {int(known_grams)}g! (Scale: {new_scale:,.1f} cts/g)",
            fg=SUCCESS_COLOR
        )

    def go_back(self):
        self.polling_active = False
        self.pending_action = None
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
        h = 20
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