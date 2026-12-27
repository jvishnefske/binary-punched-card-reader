"""Terminal drawing: banners through figlet/toilet, tables, cursor positioning."""
import subprocess
from pathlib import Path

import pytest

import screentools


class Popen:
    calls = []

    def __init__(self, args, stdin=None, stdout=None):
        self.args = args
        self.stdout = stdout
        Popen.calls.append(self)

    def communicate(self, data):
        self.input = data
        return (b"ART:" + data, None) if self.stdout is subprocess.PIPE else (None, None)


@pytest.fixture
def popen(monkeypatch):
    Popen.calls = []
    monkeypatch.setattr(screentools.subprocess, "Popen", Popen)
    return Popen.calls


def test_screen_width_comes_from_tput():
    assert screentools.screenWidth == 80


def test_rainbow_banner_pipes_figlet_into_toilet(popen):
    screentools.renderFancy("Hi")
    figlet, toilet = popen
    assert figlet.args == ["figlet", "-ctf", "mono12", "-w", "80"]
    assert figlet.input == b"Hi"
    assert toilet.args == ["toilet", "-w", "80", "-f", "term", "--gay"]
    assert toilet.input == b"ART:Hi"


def test_plain_banner_uses_figlet_only(popen):
    screentools.renderFancy("Hi", "pagga", False)
    assert [p.args for p in popen] == [["figlet", "-cf", "pagga", "-w", "80"]]
    assert popen[0].input == b"Hi"


def test_display_draws_in_the_output_area(popen, capsys):
    screentools.display("abc")
    assert capsys.readouterr().out == "\x1b7\x1b[23;1f\n\x1b7\x1b[23;1f"
    assert popen[0].args[2] == "mono9"


def test_goto_output_area(capsys):
    screentools.gotoOutputArea(5, 2)
    assert capsys.readouterr().out == "\x1b7\x1b[2;5f\n\x1b7\x1b[2;5f"


def goto(y, x=1):
    code = "\x1b7\x1b[%d;%df" % (y, x)
    return code + "\n" + code


def test_clear_blanks_25_lines(capsys):
    screentools.clear()
    assert capsys.readouterr().out == goto(23) + (" " * 80 + "\n") * 25


def test_render_centered(capsys):
    screentools.renderCentered("abcd")
    assert capsys.readouterr().out == " " * 38 + "abcd\n"


def test_render_centered_highlights_every_fourth_character(capsys):
    screentools.renderCentered("abcdefg", 4)
    highlighted = "\x1b[30m\x1b[47m{}\x1b[0m"
    expected = "ab" + highlighted.format("c") + "def" + highlighted.format("g")
    assert capsys.readouterr().out == " " * 36 + expected + "\n"


def test_intro_clears_the_screen_and_draws_two_banners(popen, capsys):
    screentools.showIntro()
    assert "\x1b[2J" in capsys.readouterr().out
    assert [p.input for p in popen if p.args[0] == "figlet"] == [b"MakeICT", b"Binary  Punched  Card  Reader"]


def test_binary_table_lists_each_letter_in_five_bit_columns(capsys):
    screentools.showBinaryTable()
    out = capsys.readouterr().out
    assert out.startswith(goto(16))
    lines = [line.strip() for line in out[len(goto(16)):].split("\n") if line.strip()]
    plain = [line.replace("\x1b[30m\x1b[47m", "").replace("\x1b[0m", "") for line in lines]
    assert plain[0] == " ".join("abcdefghijklmnopqrstuvwxyz")
    assert set(plain[1]) == {"-"}
    columns = list(zip(*(row.split() for row in plain[2:7])))
    assert columns[0] == ("0", "0", "0", "0", "1")
    assert columns[25] == ("1", "1", "0", "1", "0")


def test_encoding_table_lists_letters_with_their_numbers(capsys):
    screentools.showEncodingTable()
    text = capsys.readouterr().out
    assert text.startswith(goto(16))
    rows = [line.split() for line in text[len(goto(16)):].split("\n") if line.strip()]
    assert len(rows) == 7
    assert rows[0][:4] == ["a", "1", "h", "8"]
    assert rows[4][-2:] == ["z", "26"]


def test_demo_types_out_a_name(popen, monkeypatch, capsys):
    import runpy
    import sys
    import types

    espeak = types.ModuleType("espeak")
    espeak.core = types.ModuleType("espeak.core")
    monkeypatch.setitem(sys.modules, "espeak", espeak)
    monkeypatch.setitem(sys.modules, "espeak.core", espeak.core)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(subprocess, "Popen", Popen)
    monkeypatch.setattr(subprocess, "check_output", lambda args: b"80\n")
    runpy.run_path(str(Path(screentools.__file__)), run_name="__main__")
    typed = [p.input for p in popen if p.args[:3] == ["figlet", "-ctf", "mono9"]]
    assert typed == [b"d", b"do", b"dom", b"domi", b"domin", b"domini", b"dominic"]
    assert capsys.readouterr().out.endswith("\n")
