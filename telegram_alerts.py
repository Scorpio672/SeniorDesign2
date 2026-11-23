"""Optional Telegram low-spice notifications for the Raspberry Pi spice rack. 
SO THIS CODE, REQUIRES A TELEGRAM BOT, AND WE CAN USE IT FOR ALERTS

Configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the app environment.
Uses only Python's standard library; no additional pip package required.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LOW_THRESHOLD_G = float(os.getenv('LOW_SPICE_THRESHOLD_G', '20'))
RESET_THRESHOLD_G = float(os.getenv('LOW_SPICE_RESET_G', '25'))
RETRY_INTERVAL_S = 300
STATE_PATH = Path(__file__).with_name('telegram_alert_state.json')

class TelegramLowSpiceAlerts:
    def __init__(self):
        self.token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
        self.chat_id = os.getenv('TELEGRAM_CHAT_ID', '').strip()
        self.enabled = bool(self.token and self.chat_id)
        self.lock = threading.Lock()
        self.pending = set()
        self.last_attempt = {}
        try:
            with STATE_PATH.open('r', encoding='utf-8') as f:
                self.alerted = set(json.load(f).get('alerted', []))
        except (OSError, ValueError, TypeError):
            self.alerted = set()
        if not self.enabled:
            print('Telegram alerts disabled: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.')

    def _save(self):
        try:
            tmp = STATE_PATH.with_suffix('.tmp')
            with tmp.open('w', encoding='utf-8') as f:
                json.dump({'alerted': sorted(self.alerted)}, f, indent=2)
            os.replace(tmp, STATE_PATH)
        except OSError as exc:
            print('Could not save Telegram alert state:', exc)

    def _send(self, message):
        url = 'https://api.telegram.org/bot' + self.token + '/sendMessage'
        body = urllib.parse.urlencode({'chat_id': self.chat_id, 'text': message}).encode('utf-8')
        req = urllib.request.Request(url, data=body, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                payload = json.load(response)
            return payload.get('ok') is True
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            print('Telegram alert failed:', exc)
            return False

    def check(self, name, level, location, grams, calibrated=True, valid_reading=True):
        """Call only after a fresh, valid physical sensor reading."""
        if not self.enabled or not calibrated or not valid_reading or not name or name.upper().startswith('EMPTY'):
            return
        try:
            grams = float(grams)
        except (ValueError, TypeError):
            return
        if not (0 <= grams < float('inf')):
            return
        key = f'L{level}_S{location}'
        with self.lock:
            if grams >= RESET_THRESHOLD_G:
                if key in self.alerted:
                    self.alerted.remove(key)
                    self._save()
                return
            if grams >= LOW_THRESHOLD_G or key in self.alerted or key in self.pending:
                return
            now = time.monotonic()
            if now - self.last_attempt.get(key, -1e10) < RETRY_INTERVAL_S:
                return
            self.last_attempt[key] = now
            self.pending.add(key)

        def worker():
            message = (f'LOW SPICE ALERT!\n\n{name}\n'
                       f'Level {level}, Slot {location}\n'
                       f'Remaining: {grams:.1f} g\n\nPlease refill this canister.')
            success = self._send(message)
            with self.lock:
                self.pending.discard(key)
                if success:
                    self.alerted.add(key)
                    self._save()

        threading.Thread(target=worker, daemon=True, name='telegram-spice-alert').start()

    def send_test(self):
        """Manual connectivity test; call from a terminal if desired."""
        return self.enabled and self._send('Spice Rack connected successfully!')

alerts = TelegramLowSpiceAlerts()
