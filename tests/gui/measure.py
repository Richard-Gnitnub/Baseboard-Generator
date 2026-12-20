"""Measure lines executed by the real macro inside disposable FreeCAD."""
import dis
import os
from pathlib import Path
import sys
import types

import FreeCADGui as Gui


def executable(code):
    lines = {line for _, line in dis.findlinestarts(code) if line and line > 0}
    for obj in code.co_consts:
        if isinstance(obj, types.CodeType):
            lines.update(executable(obj))
    return lines


def start():
    root = Path(os.environ['V17_GUI_ROOT'])
    if (Path(__file__) != root / 'Measure.FCMacro'
            or os.environ['V17_GUI_PID'] != str(os.getpid())
            or Path.home() != root / 'profile'):
        raise RuntimeError("Test launcher required")
    path = root / 'Baseboard_V17.FCMacro'
    lines = executable(compile(path.read_bytes(), str(path), 'exec'))
    seen = set()
    def measure(code, line):
        if code.co_filename == str(path):
            seen.add(line)
    monitor = sys.monitoring
    slot = monitor.COVERAGE_ID
    monitor.use_tool_id(slot, 'V17 macro coverage')
    monitor.register_callback(slot, monitor.events.LINE, measure)
    monitor.set_events(slot, monitor.events.LINE)
    Gui.getMainWindow()._v17Coverage = (lines, seen)


start()
