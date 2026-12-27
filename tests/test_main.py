"""Decoding punched cards, the display loop, the secret words, and start-up."""
import signal

import pytest

from conftest import gpio


def holes(*punched):
    """Pin levels for a card under the sensors: a punched hole reads 0."""
    return {pin: 0 if punched[i] else 1 for i, pin in enumerate([22, 23, 4, 17, 27])}


@pytest.fixture
def set_pins(monkeypatch):
    return lambda levels: monkeypatch.setattr(gpio, "levels", levels)


def pass_card(reader, set_pins, *punched):
    set_pins(holes(*punched))
    reader.read_card_once()
    set_pins({})
    reader.read_card_once()


@pytest.mark.parametrize(
    ("bits", "value"),
    [((0, 0, 0, 0, 1), 1), ((1, 1, 0, 1, 0), 26), ((1, 1, 1, 1, 0), 30), ((True, False, False, False, False), 16)],
)
def test_holes_to_value_reads_most_significant_first(reader, bits, value):
    assert reader.holes_to_value(bits) == value


@pytest.mark.parametrize(
    ("value", "escape", "decoded"),
    [
        (1, False, ("a", False)),
        (26, False, ("z", False)),
        (27, False, ("-", False)),
        (28, False, ("!", False)),
        (29, False, (" ", False)),
        (30, False, ("", True)),
        (7, True, ("7", False)),
        (30, True, ("30", False)),
    ],
)
def test_decode_value(reader, value, escape, decoded):
    assert reader.decode_value(value, escape) == decoded


def test_a_card_is_decoded_after_it_leaves_the_sensors(reader, set_pins):
    set_pins(holes(0, 1, 0, 0, 0))
    reader.read_card_once()
    assert reader.buffer == ""
    assert reader.holeStates == [False, True, False, False, False]
    set_pins({})
    reader.read_card_once()
    assert reader.buffer == "h"
    assert reader.holeStates == [0] * 5


def test_cards_spell_words_with_escaped_numbers(reader, set_pins):
    for card in [(0, 1, 0, 0, 0), (0, 1, 0, 0, 1), (1, 1, 1, 0, 1), (1, 1, 1, 1, 0), (0, 0, 1, 1, 1)]:
        pass_card(reader, set_pins, *card)
    assert reader.buffer == "hi 7"


def test_blank_and_fully_punched_cards_add_nothing(reader, set_pins):
    pass_card(reader, set_pins, 0, 0, 0, 0, 0)
    pass_card(reader, set_pins, 1, 1, 1, 1, 1)
    assert reader.buffer == ""


def test_check_pins_keeps_reading(reader, monkeypatch):
    reads = []

    def read():
        reads.append(True)
        if len(reads) == 3:
            raise StopIteration

    monkeypatch.setattr(reader, "read_card_once", read)
    with pytest.raises(StopIteration):
        reader.checkPins()
    assert len(reads) == 3


def test_display_speaks_and_shows(reader):
    reader.display("hello", pronounced="h")
    assert reader.events == [
        ("system", 'espeak -ven "h" 2>/dev/null | aplay -q > /dev/null 2>&1 &'),
        ("display", "hello"),
    ]
    reader.events.clear()
    reader.display("hi")
    assert reader.events[0] == ("system", 'espeak -ven "hi" 2>/dev/null | aplay -q > /dev/null 2>&1 &')


def test_new_characters_are_shown_one_at_a_time(reader):
    reader.pinStates = [1] * 5
    reader.buffer = "ab"
    reader.update_display()
    shown = [event for event in reader.events if event[0] != "system"]
    assert shown == [("clear",), ("display", "a"), ("display", "ab")]
    assert reader.bufferReadTo == 2
    reader.events.clear()
    reader.buffer = "abc"
    reader.update_display()
    assert [event for event in reader.events if event[0] != "system"] == [("display", "abc")]


def test_finished_word_is_read_out_and_cleared(reader):
    reader.buffer = " cat "
    reader.bufferReadTo = 5
    reader.update_display()
    assert ("display", "cat") in reader.events
    assert reader.buffer == ""
    assert reader.bufferReadTo == 0


def test_nothing_happens_while_a_card_is_in_the_reader(reader):
    reader.pinStates = [1, 0, 1, 1, 1]
    reader.buffer = "cat"
    reader.bufferReadTo = 3
    reader.update_display()
    assert reader.events == []
    assert reader.buffer == "cat"


def test_konami_word_toggles_help_mode(reader):
    reader.run_command("uuddlrlrbas")
    assert reader.helpMode is True
    assert ("display", "I can help!") in reader.events
    assert reader.events[-2:] == [("intro",), ("binary table",)]
    reader.events.clear()
    reader.run_command("uuddlrlrbas")
    assert reader.helpMode is False
    assert ("display", "You can do it!") in reader.events
    assert reader.events[-2:] == [("intro",), ("encoding table",)]


def test_empty_word_does_nothing(reader):
    reader.run_command("")
    assert reader.events == []


@pytest.mark.parametrize(("word", "commands"), [("shell", ["reset"]), ("shutdown", ["poweroff", "reset"])])
def test_shell_and_shutdown_words_say_goodbye(reader, word, commands):
    with pytest.raises(SystemExit) as exc:
        reader.run_command(word)
    assert exc.value.code == 0
    assert ("display", "Goodbye!") in reader.events
    assert [cmd for kind, cmd in reader.events if kind == "system" and "espeak" not in cmd] == commands


def test_main_sets_up_the_pins_and_says_goodbye_on_ctrl_c(reader, monkeypatch):
    handlers = {}
    started = []
    monkeypatch.setattr(reader.signal, "signal", handlers.__setitem__)

    class Thread:
        def __init__(self, target):
            self.target = target
            self.daemon = False

        def start(self):
            started.append((self.target, self.daemon))

    monkeypatch.setattr(reader.threading, "Thread", Thread)

    def interrupted():
        raise KeyboardInterrupt

    monkeypatch.setattr(reader, "update_display", interrupted)
    before = gpio.setup_calls
    with pytest.raises(SystemExit):
        reader.main()
    assert gpio.setup_calls == before + 1
    assert gpio.modes == {22: 0, 23: 0, 4: 0, 17: 0, 27: 0}
    assert handlers[signal.SIGTERM] is reader.sayGoodbyeAndExit
    assert started == [(reader.checkPins, True)]
    assert reader.events[:2] == [("intro",), ("encoding table",)]
    assert ("display", "Goodbye!") in reader.events


def test_main_loop_keeps_updating_the_display(reader, monkeypatch):
    monkeypatch.setattr(reader.signal, "signal", lambda *args: None)
    monkeypatch.setattr(reader.threading, "Thread", lambda target: type("T", (), {"start": lambda self: None})())
    calls = []

    def update():
        calls.append(True)
        if len(calls) == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(reader, "update_display", update)
    with pytest.raises(SystemExit):
        reader.main()
    assert len(calls) == 3
