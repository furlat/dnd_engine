"""XYZ packed-cell boundary: same XY on two supports remains two addresses.

Input is a support set or wire payload; output is its exact decoded support set.
This qualifies the codec, not the future live player reducer or SDK migration.
"""

import pytest
from pydantic import TypeAdapter, ValidationError

from dnd.core.planes import pack_planes, plane_positions
from dnd.types.cells import PlaneMasks


PLANES = TypeAdapter(PlaneMasks)


def test_stacked_cells_survive_packed_wire_and_lower_only_removal():
    positions = [(4, 7, 2), (4, 7, 0), (5, 7, 0), (4, 7, 2)]
    packed = pack_planes(positions)
    wire = PLANES.dump_json(packed)
    assert PLANES.dump_python(packed, mode='json') == [
        {'z': 0, 'cells': {'x0': 4, 'y0': 7, 'width': 2, 'height': 1, 'bits': 'Aw=='}},
        {'z': 2, 'cells': {'x0': 4, 'y0': 7, 'width': 1, 'height': 1, 'bits': 'AQ=='}},
    ]
    decoded = plane_positions(PLANES.validate_json(wire))
    assert decoded == [(4, 7, 0), (5, 7, 0), (4, 7, 2)]
    removed = plane_positions(PLANES.validate_json(PLANES.dump_json(pack_planes([(4, 7, 0)]))))
    assert set(decoded) - set(removed) == {(5, 7, 0), (4, 7, 2)}


def test_empty_and_negative_plane_are_explicit():
    assert PLANES.dump_json(pack_planes([])) == b'[]'
    assert plane_positions(PLANES.validate_json(b'[]')) == []
    assert plane_positions(pack_planes([(0, 0, -1)])) == [(0, 0, -1)]


@pytest.mark.parametrize('z', [True, 1.2, '2'])
def test_plane_height_rejects_noninteger_wire_values(z):
    with pytest.raises(ValidationError):
        PLANES.validate_python([{'z': z, 'cells': {'x0': 0, 'y0': 0, 'width': 0, 'height': 0, 'bits': b''}}])


@pytest.mark.parametrize('levels', [(0, 0), (2, 0)])
def test_noncanonical_plane_order_is_rejected(levels):
    with pytest.raises(ValidationError):
        PLANES.validate_python([{'z': z, 'cells': {'x0': 0, 'y0': 0, 'width': 1, 'height': 1, 'bits': b'\x01'}}
                                for z in levels])


def test_empty_plane_must_be_omitted():
    with pytest.raises(ValidationError):
        PLANES.validate_python([{'z': 0, 'cells': {'x0': 0, 'y0': 0, 'width': 0, 'height': 0, 'bits': b''}}])
