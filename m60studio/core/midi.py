# -*- coding: utf-8 -*-
"""MIDI 和弦理论 + USB-MIDI 输出封装(mido + python-rtmidi)。"""
from __future__ import annotations

try:
    import mido

    MIDO_AVAILABLE = True
except Exception:  # noqa: BLE001
    mido = None
    MIDO_AVAILABLE = False

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
}

CHORD_QUALITIES = {
    "maj": ("大三和弦", "", [0, 4, 7]),
    "min": ("小三和弦", "m", [0, 3, 7]),
    "dom7": ("属七和弦", "7", [0, 4, 7, 10]),
    "maj7": ("大七和弦", "maj7", [0, 4, 7, 11]),
    "min7": ("小七和弦", "m7", [0, 3, 7, 10]),
    "sus2": ("挂二和弦", "sus2", [0, 2, 7]),
    "sus4": ("挂四和弦", "sus4", [0, 5, 7]),
    "dim": ("减三和弦", "dim", [0, 3, 6]),
    "aug": ("增三和弦", "aug", [0, 4, 8]),
    "add9": ("加九和弦", "add9", [0, 4, 7, 14]),
    "six": ("大六和弦", "6", [0, 4, 7, 9]),
    "min6": ("小六和弦", "m6", [0, 3, 7, 9]),
}

MAJOR_DEGREES = ["I", "ii", "iii", "IV", "V", "vi", "vii°"]
MINOR_DEGREES = ["i", "ii°", "III", "iv", "v", "VI", "VII"]

PROGRESSIONS = [
    ("I – V – vi – IV", [0, 4, 5, 3]),
    ("I – vi – IV – V", [0, 5, 3, 4]),
    ("ii – V – I – I", [1, 4, 0, 0]),
    ("I – IV – V – I", [0, 3, 4, 0]),
    ("vi – IV – I – V", [5, 3, 0, 4]),
    ("I – V – vi – iii – IV – I – IV – V", [0, 4, 5, 2, 3, 0, 3, 4]),
    ("i – VI – III – VII", [0, 5, 2, 6]),
    ("i – iv – v – i", [0, 3, 4, 0]),
]


def chord_name(root_pc: int, quality: str) -> str:
    suffix = CHORD_QUALITIES.get(quality, ("", "", []))[1]
    return NOTE_NAMES[root_pc % 12] + suffix


def chord_notes(root_pc: int, quality: str, octave: int = 4, inversion: int = 0):
    intervals = CHORD_QUALITIES[quality][2]
    base = 12 * (octave + 1) + (root_pc % 12)
    notes = [base + i for i in intervals]
    for _ in range(inversion % max(1, len(notes))):
        notes.append(notes.pop(0) + 12)
    return notes


def midi_note_name(note: int) -> str:
    return "%s%d" % (NOTE_NAMES[note % 12], note // 12 - 1)


def make_chord(root_pc: int, quality: str, octave: int = 4, inversion: int = 0, degree: str = "") -> dict:
    notes = chord_notes(root_pc, quality, octave, inversion)
    return {
        "root_pc": root_pc % 12,
        "quality": quality,
        "name": chord_name(root_pc, quality),
        "degree": degree,
        "notes": notes,
        "note_names": [midi_note_name(n) for n in notes],
        "label": CHORD_QUALITIES.get(quality, ("", "", []))[0],
    }


def diatonic_chords(root_pc: int, scale: str = "major", octave: int = 4, inversion: int = 0):
    intervals = SCALES.get(scale, SCALES["major"])
    degrees = MAJOR_DEGREES if scale == "major" else MINOR_DEGREES
    out = []
    for d in range(7):
        r = intervals[d]
        third = intervals[(d + 2) % 7] + (12 if d + 2 >= 7 else 0)
        fifth = intervals[(d + 4) % 7] + (12 if d + 4 >= 7 else 0)
        rel = (third - r, fifth - r)
        if rel == (4, 7):
            quality = "maj"
        elif rel == (3, 7):
            quality = "min"
        elif rel == (3, 6):
            quality = "dim"
        else:
            quality = "aug"
        chord = make_chord((root_pc + r) % 12, quality, octave, inversion, degrees[d])
        out.append(chord)
    return out


def extra_chords(root_pc: int, scale: str = "major", octave: int = 4, inversion: int = 0):
    """5 个常用变化和弦,与 7 个调内和弦组成 12 个和弦垫。"""
    if scale == "major":
        specs = [
            ("V7", 7, "dom7"),
            ("iv", 5, "min"),
            ("♭VI", 8, "maj"),
            ("♭VII", 10, "maj"),
            ("♭III", 3, "maj"),
        ]
    else:
        specs = [
            ("V7", 7, "dom7"),
            ("IV", 5, "maj"),
            ("♭II", 1, "maj"),
            ("♭VI", 8, "maj"),
            ("♭VII", 10, "maj"),
        ]
    return [make_chord((root_pc + offset) % 12, quality, octave, inversion, degree) for degree, offset, quality in specs]


def all_pad_chords(root_pc: int, scale: str = "major", octave: int = 4, inversion: int = 0):
    return diatonic_chords(root_pc, scale, octave, inversion) + extra_chords(root_pc, scale, octave, inversion)


def chord_mask(notes) -> int:
    """和弦音高类 → 数字行 1–= 键位掩码(ALL_KEYS 索引 1..12)。"""
    mask = 0
    for note in notes:
        mask |= 1 << (1 + (note % 12))
    return mask


class MidiOutput:
    def __init__(self):
        self._port = None
        self._name = ""
        self._virtual = False

    @staticmethod
    def list_ports():
        if not MIDO_AVAILABLE:
            return []
        try:
            return list(mido.get_output_names())
        except Exception:  # noqa: BLE001
            return []

    def open(self, name: str, virtual: bool = False):
        self.close()
        if not MIDO_AVAILABLE:
            raise RuntimeError("未安装 mido / python-rtmidi")
        self._port = mido.open_output(name, virtual=virtual)
        self._name = name
        self._virtual = virtual
        return True

    def close(self):
        if self._port is not None:
            try:
                self._port.close()
            except Exception:  # noqa: BLE001
                pass
            self._port = None
            self._name = ""
            self._virtual = False

    def is_open(self) -> bool:
        return self._port is not None

    def name(self) -> str:
        return self._name

    def is_virtual(self) -> bool:
        return self._virtual

    def send(self, msg) -> bool:
        if self._port is None:
            return False
        try:
            self._port.send(msg)
            return True
        except Exception:  # noqa: BLE001
            return False

    def note_on(self, note: int, velocity: int = 100, channel: int = 0) -> bool:
        if not MIDO_AVAILABLE:
            return False
        return self.send(mido.Message("note_on", note=int(note), velocity=int(velocity), channel=int(channel)))

    def note_off(self, note: int, channel: int = 0) -> bool:
        if not MIDO_AVAILABLE:
            return False
        return self.send(mido.Message("note_off", note=int(note), velocity=0, channel=int(channel)))

    def all_notes_off(self, channel: int = 0) -> bool:
        if not MIDO_AVAILABLE:
            return False
        return self.send(mido.Message("control_change", control=123, value=0, channel=int(channel)))
