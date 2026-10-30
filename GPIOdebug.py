import tkinter as tk
from tkinter import ttk
from gpiozero import LED, DigitalInputDevice

# Complete mapping of standard 40-pin header: (Physical Pin, BCM GPIO)
# Sorted strictly by physical pin number. Excludes Power, Ground, and DNC pins.
PIN_MAP = [
    (3, 2), (5, 3), (7, 4), (8, 14), (10, 15), (11, 17), (12, 18),
    (13, 27), (15, 22), (16, 23), (18, 24), (19, 10), (21, 9),
    (22, 25), (23, 11), (24, 8), (26, 7), (29, 5), (31, 6),
    (32, 12), (33, 13), (35, 19), (36, 16), (37, 26), (38, 20), (40, 21)
]

class GPIODebugger(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Raspberry Pi GPIO Tool")
        self.geometry("620x500") # Reduced height to demonstrate scrolling
        
        self.devices = {}         
        self.pulse_buttons = {}   
        self.input_labels = {}    
        self.polling = False      

        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Create Notebook (Tabs)
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(expand=True, fill='both', padx=10, pady=10)

        # Tab 1: Outputs
        self.out_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.out_tab, text="Outputs (Pulse)")
        self.out_inner_frame = self.create_scrollable_tab(self.out_tab)
        self.build_output_tab(self.out_inner_frame)

        # Tab 2: Inputs
        self.in_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.in_tab, text="Inputs (Debug)")
        self.in_inner_frame = self.create_scrollable_tab(self.in_tab)
        self.build_input_tab(self.in_inner_frame)

        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_change)

    def create_scrollable_tab(self, parent):
        """Creates a canvas and scrollbar inside the given parent frame."""
        canvas = tk.Canvas(parent, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner_frame = ttk.Frame(canvas)

        # Configure canvas to dynamically resize scroll region
        inner_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=inner_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Mouse wheel support across OS architectures (Windows/Mac & Linux/Pi)
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        def _on_mousewheel_up(event):
            canvas.yview_scroll(-1, "units")
        def _on_mousewheel_down(event):
            canvas.yview_scroll(1, "units")

        # Only bind scrolling when the mouse is hovering over this specific canvas
        canvas.bind('<Enter>', lambda e: [
            canvas.bind_all("<MouseWheel>", _on_mousewheel),
            canvas.bind_all("<Button-4>", _on_mousewheel_up),
            canvas.bind_all("<Button-5>", _on_mousewheel_down)
        ])
        canvas.bind('<Leave>', lambda e: [
            canvas.unbind_all("<MouseWheel>"),
            canvas.unbind_all("<Button-4>"),
            canvas.unbind_all("<Button-5>")
        ])

        return inner_frame

    def build_output_tab(self, container):
        warning = "WARNING: Ensure pins are not wired directly to ground/VCC before pulsing!"
        ttk.Label(container, text=warning, foreground="red", font=("Arial", 10, "bold")).grid(row=0, column=0, columnspan=4, pady=10)

        for i, (phys, bcm) in enumerate(PIN_MAP):
            col_offset = (i % 2) * 2
            row = (i // 2) + 1

            label_text = f"Pin {phys} (GPIO {bcm})"
            ttk.Label(container, text=label_text, width=15).grid(row=row, column=col_offset, padx=5, pady=8, sticky="e")

            btn = ttk.Button(container, text="Start Pulse", width=12, command=lambda p=phys: self.toggle_pulse(p))
            btn.grid(row=row, column=col_offset+1, padx=5, pady=8, sticky="w")
            self.pulse_buttons[phys] = btn

    def build_input_tab(self, container):
        ttk.Label(container, text="Reading all available GPIO pins in real-time...", font=("Arial", 10, "bold")).grid(row=0, column=0, columnspan=4, pady=10)

        for i, (phys, bcm) in enumerate(PIN_MAP):
            col_offset = (i % 2) * 2
            row = (i // 2) + 1

            label_text = f"Pin {phys} (GPIO {bcm})"
            ttk.Label(container, text=label_text, width=15).grid(row=row, column=col_offset, padx=5, pady=8, sticky="e")

            state_lbl = tk.Label(container, text="---", width=8, relief="sunken", bg="gray", fg="white", font=("Courier", 10, "bold"))
            state_lbl.grid(row=row, column=col_offset+1, padx=5, pady=8, sticky="w")
            self.input_labels[phys] = state_lbl

    def cleanup_devices(self):
        for phys, dev in self.devices.items():
            if isinstance(dev, LED):
                dev.off() # Force stop any active background blinking
            dev.close()
        self.devices.clear()

    def set_all_inputs(self):
        self.polling = False
        self.cleanup_devices()
        
        for phys, _ in PIN_MAP:
            try:
                self.devices[phys] = DigitalInputDevice(f"BOARD{phys}", pull_up=False, active_state=True)
            except Exception as e:
                print(f"Error on Pin {phys}: {e}")
                
        self.polling = True
        self.poll_inputs()

    def set_output_mode(self):
        self.polling = False
        self.cleanup_devices()
        for btn in self.pulse_buttons.values():
            btn.config(text="Start Pulse")

    def on_tab_change(self, event):
        selected_tab = event.widget.select()
        tab_text = event.widget.tab(selected_tab, "text")

        if "Inputs" in tab_text:
            self.set_all_inputs()
        else:
            self.set_output_mode()

    def toggle_pulse(self, phys_pin):
        btn = self.pulse_buttons[phys_pin]
        
        if btn.cget("text") == "Start Pulse":
            if phys_pin not in self.devices or not isinstance(self.devices[phys_pin], LED):
                if phys_pin in self.devices:
                    self.devices[phys_pin].close()
                try:
                    self.devices[phys_pin] = LED(f"BOARD{phys_pin}")
                except Exception as e:
                    btn.config(text="Error")
                    print(f"Failed to set Pin {phys_pin} as Output: {e}")
                    return

            self.devices[phys_pin].blink(on_time=0.5, off_time=0.5)
            btn.config(text="Stop Pulse")
        else:
            if phys_pin in self.devices:
                self.devices[phys_pin].off()
            btn.config(text="Start Pulse")

    def poll_inputs(self):
        if not self.polling:
            return

        for phys, _ in PIN_MAP:
            if phys in self.devices and isinstance(self.devices[phys], DigitalInputDevice):
                val = self.devices[phys].value
                lbl = self.input_labels[phys]
                
                if val:
                    lbl.config(text="HIGH", bg="green", fg="white")
                else:
                    lbl.config(text="LOW", bg="red", fg="white")

        self.after(100, self.poll_inputs)

    def on_closing(self):
        self.polling = False
        self.cleanup_devices()
        self.destroy()

if __name__ == "__main__":
    app = GPIODebugger()
    app.mainloop()