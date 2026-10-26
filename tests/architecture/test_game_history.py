"""Capture reads one plain history shape; replay never fills the native queue."""

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_capture_history_access_is_through_the_plain_record():
    tree = ast.parse((ROOT / 'dnd/player/capture.py').read_text())
    assert not any(isinstance(node, ast.Name) and node.id == 'EventQueue' for node in ast.walk(tree))
    assert not any(isinstance(node, ast.ImportFrom) and any(alias.name == 'EventQueue' for alias in node.names)
        for node in ast.walk(tree))
    history = ast.parse((ROOT / 'dnd/player/history.py').read_text())
    record = next(node for node in history.body if isinstance(node, ast.ClassDef) and node.name == 'HistoryRecord')
    assert not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in record.body)


def test_passive_replay_never_imports_or_populates_event_queue():
    tree = ast.parse((ROOT / 'dnd/player/game_replay.py').read_text())
    assert not any(isinstance(node, ast.Name) and node.id == 'EventQueue' for node in ast.walk(tree))
    assert not any(isinstance(node, ast.ImportFrom) and any(alias.name == 'EventQueue' for alias in node.names)
        for node in ast.walk(tree))
