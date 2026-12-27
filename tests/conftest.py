"""Load the reader's software with its hardware replaced.

wiringpi2 (the Raspberry Pi GPIO library) is replaced by a fake whose pins the
tests set, and `tput cols` (read when screentools is imported) by a fixed width.
espeak, figlet, toilet and the power commands are never run.
"""
import subprocess
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

SOFTWARE = Path(__file__).resolve().parent.parent / "software"


class FakeGPIO(types.ModuleType):
    def __init__(self):
        super().__init__("wiringpi2")
        self.levels = {}
        self.modes = {}
        self.setup_calls = 0

    def wiringPiSetupGpio(self):
        self.setup_calls += 1

    def pinMode(self, pin, mode):
        self.modes[pin] = mode

    def digitalRead(self, pin):
        return self.levels.get(pin, 1)


gpio = FakeGPIO()
sys.modules["wiringpi2"] = gpio
sys.path.insert(0, str(SOFTWARE))

with mock.patch.object(subprocess, "check_output", return_value=b"80\n"):
    import screentools  # noqa: E402
import main  # noqa: E402


@pytest.fixture
def reader(monkeypatch):
    """main with fresh state; screen and speech calls recorded."""
    monkeypatch.setattr(main, "buffer", "")
    monkeypatch.setattr(main, "bufferReadTo", 0)
    monkeypatch.setattr(main, "escapeFlag", False)
    monkeypatch.setattr(main, "helpMode", False)
    monkeypatch.setattr(main, "holeStates", [0] * 5)
    monkeypatch.setattr(main, "pinStates", [0] * 5)
    monkeypatch.setattr(main.time, "sleep", lambda seconds: None)
    events = []
    monkeypatch.setattr(main.os, "system", lambda command: events.append(("system", command)))
    monkeypatch.setattr(screentools, "display", lambda text: events.append(("display", text)))
    monkeypatch.setattr(screentools, "clear", lambda: events.append(("clear",)))
    monkeypatch.setattr(screentools, "showIntro", lambda: events.append(("intro",)))
    monkeypatch.setattr(screentools, "showBinaryTable", lambda: events.append(("binary table",)))
    monkeypatch.setattr(screentools, "showEncodingTable", lambda: events.append(("encoding table",)))
    monkeypatch.setattr(gpio, "levels", {})
    monkeypatch.setattr(main, "events", events, raising=False)
    return main
