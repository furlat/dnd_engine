"""Regression tests for `mapeditor.backend` and `mapeditor.flat_solvers`."""

from __future__ import annotations

import pytest

from mapeditor.backend import (
    FLAT_POLICIES,
    Document,
    Request,
    app,
    health,
    probe,
)
from mapeditor.solvers import SOLVERS

ALL_SOLVERS = (*SOLVERS, *FLAT_POLICIES)


def _two_storey_document(*, door_open: bool = False, include_cliff: bool = False) -> Document:
    floors = [{"x": x, "y": y, "z": 0} for x in range(6) for y in range(5)]
    floors += [
        {"x": x, "y": y, "z": 2}
        for x in range(6)
        for y in range(5)
        if (x, y) != (1, 2)
    ]
    edges = [
        {
            "x": 2,
            "y": y,
            "z": 0,
            "side": "east",
            "kind": "door" if y == 2 else "wall",
            "open": door_open if y == 2 else False,
            "height": 2,
        }
        for y in range(5)
    ]
    if include_cliff:
        edges.append({"x": 0, "y": 2, "z": 0, "side": "east", "kind": "cliff", "height": 2})
    return Document(
        name="two_storey_probe",
        floors=floors,
        edges=edges,
        links=[{"a": (0, 2, 0), "b": (2, 2, 2), "cost_feet": 10}],
    )


def test_mapeditor_backend_health_and_app_import() -> None:
    assert app.title == "XYZ playground"
    payload = health()
    assert payload["status"] == "ok"
    assert payload["solvers"] == list(ALL_SOLVERS)


@pytest.mark.parametrize("solver", ALL_SOLVERS)
def test_door_blocks_and_admits_sight_across_all_solvers(solver: str) -> None:
    closed_doc = _two_storey_document(door_open=False)
    open_doc = _two_storey_document(door_open=True)

    closed = probe(Request(document=closed_doc, origin=(0, 2, 0), solver=solver, range_feet=40))
    opened = probe(Request(document=open_doc, origin=(0, 2, 0), solver=solver, range_feet=40))

    assert (0, 2, 0) in closed["reached"]
    assert (4, 2, 0) not in closed["reached"]
    assert (4, 2, 0) in opened["reached"]


def test_exact_solvers_agree_and_scene_preparation_is_reused() -> None:
    doc = _two_storey_document(door_open=True)
    first = probe(Request(document=doc, origin=(0, 2, 0), solver="shared_xy", range_feet=40, compare=True))
    second = probe(Request(document=doc, origin=(1, 2, 0), solver="flat_layers", range_feet=40))

    assert first["comparison"] is not None
    assert first["comparison"]["solver"] == "reference"
    assert first["comparison"]["mismatches"] == []
    assert second["timing"]["preparation_reused"] is True


def test_flat_layers_diagonal_corner_and_cliff_bits() -> None:
    # Two walls forming a tight corner around (1, 1) block the diagonal step (0, 0) -> (1, 1).
    corner_doc = Document(
        name="corner_probe",
        floors=[{"x": x, "y": y, "z": 0} for x in range(3) for y in range(3)],
        edges=[
            {"x": 0, "y": 0, "z": 0, "side": "east", "kind": "wall", "height": 2},
            {"x": 0, "y": 0, "z": 0, "side": "south", "kind": "wall", "height": 2},
        ],
    )
    corner_res = probe(Request(document=corner_doc, origin=(0, 0, 0), solver="flat_layers", range_feet=30))
    assert (1, 1, 0) not in corner_res["reached"]

    # Cliff edge blocks same-floor sight on z=0 (upper entry bits) while leaving cross-floor
    # architecture bits unblocked (lower entry bits).
    cliff_doc = _two_storey_document(door_open=False, include_cliff=True)
    cliff_res = probe(Request(document=cliff_doc, origin=(0, 2, 0), solver="flat_layers", range_feet=40))
    assert (1, 2, 0) not in cliff_res["reached"]
    assert (2, 2, 2) in cliff_res["reached"]


def test_multistorey_movement_probe_crosses_vertical_link() -> None:
    doc = _two_storey_document(door_open=False)
    mv = probe(
        Request(
            document=doc,
            origin=(0, 2, 0),
            destination=(4, 2, 2),
            query="movement",
            range_feet=100,
        )
    )
    assert mv["solver"] == "floor_graph"
    assert mv["route_cost_feet"] is not None and mv["route_cost_feet"] > 0
    assert any(pt[2] == 0 for pt in mv["route"])
    assert any(pt[2] == 2 for pt in mv["route"])
