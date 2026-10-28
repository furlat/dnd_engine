"""Observable sandbox query rules, through the same HTTP boundary as the editor."""

import random

from fastapi.testclient import TestClient
import pytest

from mapeditor.backend import app

client = TestClient(app)


def scene(positions, edges=()):
    return {'version': 1, 'floors': [dict(zip(('x', 'y', 'z'), p)) for p in positions],
            'edges': list(edges)}


def boundary(kind='wall', opened=False, z=0):
    return {'x': 0, 'y': 0, 'z': z, 'side': 'east', 'kind': kind, 'open': opened, 'height': 2}


def check(document, origin=(0, 0, 0), query='vision', solver='shared_xy', **settings):
    response = client.post('/api/probe', json={'document': document, 'origin': origin,
                                              'query': query, 'solver': solver, **settings})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize('solver', ['reference', 'shared_xy'])
@pytest.mark.parametrize('kind,opened,height,passes', [
    ('wall', False, 0, False), ('wall', False, 2, True),
    ('cliff', False, 0, False), ('cliff', False, 2, True),
    ('door', False, 0, False), ('door', True, 0, True), ('window', False, 0, True),
])
def test_editable_boundaries_and_finite_height(solver, kind, opened, height, passes):
    document = scene([(0, 0, 0), (1, 0, 0)], [boundary(kind, opened, height)])
    for query in ('vision', 'light'):
        result = check(document, solver=solver, query=query)
        assert ([1, 0, 0] in result['reached']) == passes


@pytest.mark.parametrize('solver', ['reference', 'shared_xy'])
def test_open_facade_sees_several_floors_but_not_through_own_ceiling(solver):
    positions = [(x, y, z) for x in (0, 1, 12, 13) for y in (0, 1, 2) for z in (0, 2, 4)]
    document = scene(positions)
    data = check(document, origin=(1, 1, 0), solver=solver, compare=True)
    assert all([12, 1, z] in data['reached'] for z in (0, 2, 4))
    assert [1, 1, 2] not in data['reached']
    assert [1, 1, 4] not in data['reached']
    assert data['comparison']['mismatches'] == []
    assert len(data['evaluated']) == len(positions)


def test_removing_floor_opens_vertical_sight_and_requests_are_independent():
    closed = scene([(2, 0, 0), (2, 0, 2), (0, 0, 4)])
    opened = scene([(2, 0, 0), (0, 0, 4)])
    settings = {'origin': (2, 0, 0), 'eye_height': 1.8}
    assert [0, 0, 4] not in check(closed, **settings)['reached']
    assert [0, 0, 4] in check(opened, **settings)['reached']
    assert [0, 0, 4] not in check(closed, **settings)['reached']


def test_window_and_door_movement_and_disconnected_floors():
    positions = [(0, 0, 0), (1, 0, 0), (1, 0, 2)]
    assert check(scene(positions, [boundary('window')]), query='movement')['reached'] == [[0, 0, 0]]
    reached = check(scene(positions, [boundary('door', True)]), query='movement')['reached']
    assert [1, 0, 0] in reached and [1, 0, 2] not in reached
    linked = scene(positions)
    linked['links'] = [{'a': [1, 0, 0], 'b': [1, 0, 2]}]
    assert [1, 0, 2] in check(linked, query='movement')['reached']


def test_light_ranges_are_three_dimensional():
    data = check(scene([(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)]), query='light', range_feet=10)
    assert data['bright'] == [[0, 0, 0], [1, 0, 0]]
    assert data['reached'] == [[0, 0, 0], [1, 0, 0], [2, 0, 0]]


def test_random_overlap_holes_corners_and_windows_agree():
    rng = random.Random(622)
    for _ in range(30):
        positions = [(x, y, z) for x in range(-2, 5) for y in range(-2, 3) for z in (0, 2, 4) if rng.random() > .35]
        edges = [{'x': x, 'y': y, 'z': z, 'side': rng.choice(['east', 'south']),
                  'kind': rng.choice(['wall', 'window', 'door']), 'open': rng.choice([False, True]), 'height': rng.choice([1, 2, 3])}
                 for x, y, z in rng.sample(positions, min(20, len(positions)))]
        for origin in rng.sample(positions, 3):
            data = check(scene(positions, edges), origin=origin, compare=True, eye_height=rng.choice([.5, .8, 1.8]))
            assert data['comparison']['mismatches'] == []


def test_invalid_or_ambiguous_documents_are_rejected():
    duplicate = scene([(0, 0, 0), (0, 0, 0)])
    assert client.post('/api/validate', json=duplicate).status_code == 422
    assert client.post('/api/probe', json={'document': scene([(0, 0, 0)]), 'origin': [1, 0, 0]}).status_code == 422


def test_artwork_facing_round_trips_without_changing_queries():
    document = scene([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)],
                     [boundary(), {**boundary(), 'side': 'south', 'kind': 'window'}])
    original = {query: check(document, query=query, compare=True)
                for query in ('vision', 'light', 'movement')}
    for edge in document['edges']:
        edge['flipped'] = True
    saved = client.post('/api/validate', json=document)
    assert saved.status_code == 200
    assert all(edge['flipped'] for edge in saved.json()['edges'])
    for query, before in original.items():
        after = check(saved.json(), query=query, compare=True)
        assert after['reached'] == before['reached']
        assert after['bright'] == before['bright']
        assert after['evaluated'] == before['evaluated']
        if after['comparison']:
            assert after['comparison']['mismatches'] == []


@pytest.mark.parametrize('solver', ['flat_layers', 'floor_gaps', 'ledge_near', 'height_limits', 'height_corners'])
def test_flat_same_floor_wall_window_and_door(solver):
    for kind, opened, passes in [('wall', False, False), ('window', False, True),
                                 ('door', False, False), ('door', True, True)]:
        result = check(scene([(0, 0, 0), (1, 0, 0)], [boundary(kind, opened)]), solver=solver)
        assert ([1, 0, 0] in result['reached']) == passes


def test_floor_opening_policy_blocks_ceiling_but_sees_opposite_storeys():
    positions = [(x, 0, z) for x in (0, 1, 5, 6) for z in (0, 2, 4)]
    positions += [(x, 0, 0) for x in (2, 3, 4)]
    data = check(scene(positions), solver='floor_gaps')
    assert all([5, 0, z] in data['reached'] for z in (0, 2, 4))
    assert all([0, 0, z] not in data['reached'] for z in (2, 4))
    assert [0, 0, 2] in check(scene(positions), solver='flat_layers')['reached']


def test_floor_opening_policy_sees_below_cliff_and_under_bridge():
    cliff = scene([(0, 0, 2), (1, 0, 0)], [boundary('cliff')])
    assert [1, 0, 0] in check(cliff, origin=(0, 0, 2), solver='floor_gaps')['reached']
    bridge = scene([(x, 0, z) for x in range(3) for z in (0, 2)])
    result = check(bridge, solver='floor_gaps')
    assert [2, 0, 0] in result['reached']
    assert [0, 0, 2] not in result['reached']


def test_floor_opening_policy_checks_each_intermediate_slab():
    positions = [(x, 0, z) for x in range(3) for z in (0, 2, 4)]
    positions.remove((1, 0, 2))
    assert [2, 0, 4] not in check(scene(positions), solver='floor_gaps')['reached']
    positions.remove((1, 0, 4))
    assert [2, 0, 4] in check(scene(positions), solver='floor_gaps')['reached']


def test_ledge_cutoff_is_explicit_and_edge_tiles_can_look_down():
    positions = [(x, y, 2) for x in range(-1, 2) for y in range(-1, 2)] + [(2, 0, 0)]
    document = scene(positions)
    assert [2, 0, 0] in check(document, origin=(0, 0, 2), solver='floor_gaps')['reached']
    assert [2, 0, 0] not in check(document, origin=(0, 0, 2), solver='ledge_near', ledge_distance=3)['reached']
    assert [2, 0, 0] in check(document, origin=(1, 0, 2), solver='ledge_near', ledge_distance=3)['reached']


def test_static_preparation_reuses_geometry_but_edits_and_height_rebuild():
    document = scene([(0, 0, 0), (1, 0, 0)], [boundary('door')])
    check(document, solver='floor_gaps')
    second = check(document, solver='floor_gaps')
    assert second['timing']['preparation_reused']
    document['edges'][0]['open'] = True
    opened = check(document, solver='floor_gaps')
    assert not opened['timing']['preparation_reused']
    assert [1, 0, 0] in opened['reached']
    assert not check(document, solver='floor_gaps', eye_height=.8)['timing']['preparation_reused']


@pytest.mark.parametrize('count', [4, 5, 8, 9, 16, 17, 21, 22, 25])
def test_floor_opening_policy_preserves_high_layer_bits(count):
    document = scene([(0, 0, z) for z in range(count)] + [(1, 0, 0)])
    result = check(document, solver='floor_gaps')
    assert result['reached'] == [[0, 0, 0], [1, 0, 0]]


def test_noninteger_eye_height_keeps_the_authored_floor_identity():
    document = scene([(0, 0, 1), (1, 0, 1)])
    for policy in ('floor_gaps', 'ledge_near'):
        result = check(document, origin=(0, 0, 1), solver=policy, eye_height=1.2)
        assert result['reached'] == [[0, 0, 1], [1, 0, 1]]


def test_distant_tiles_do_not_change_a_bounded_flat_query():
    document = scene([(x, y, 0) for x in range(-64, -53) for y in range(11)])
    settings = dict(origin=(-64, 5, 0), solver='floor_gaps', range_feet=25)
    before = check(document, **settings)['reached']
    document['floors'].append({'x': 64, 'y': 5, 'z': 0})
    assert check(document, **settings)['reached'] == before


def test_height_limits_bound_both_near_drop_and_upper_floor_depth():
    # Historical four-foot diagnostic geometry; production uses six-foot centres.
    cliff = scene([(0, 0, 2), (1, 0, 0), (2, 0, 0)], [boundary('cliff')])
    centre = check(cliff, origin=(0, 0, 2), solver='height_limits', eye_height=.8)
    assert [1, 0, 0] not in centre['reached']
    assert [2, 0, 0] in centre['reached']
    corners = check(cliff, origin=(0, 0, 2), solver='height_corners', eye_height=.8)
    assert [1, 0, 0] in corners['reached']
    assert [2, 0, 0] in corners['reached']
    deck = scene([(0, 0, 0)] + [(x, 0, 2) for x in range(4, 11)])
    view = check(deck, solver='height_limits', eye_height=.8)
    assert [4, 0, 2] in view['reached'] and [5, 0, 2] in view['reached']
    assert all([x, 0, 2] not in view['reached'] for x in range(6, 11))


def test_one_corner_must_clear_every_floor_not_a_different_corner_per_floor():
    # At four feet, negative-X corners hit the first slab, positive-X the second.
    document = scene([(0, 0, 0), (4, 0, 4), (0, 0, 1), (2, 0, 2)])
    assert [4, 0, 4] not in check(document, solver='height_corners', eye_height=.8)['reached']
    for removed in ((0, 0, 1), (2, 0, 2)):
        opened = scene([tuple(f[k] for k in ('x', 'y', 'z')) for f in document['floors']
                        if tuple(f[k] for k in ('x', 'y', 'z')) != removed])
        assert [4, 0, 4] in check(opened, solver='height_corners', eye_height=.8)['reached']


@pytest.mark.parametrize('solver', ['height_limits', 'height_corners'])
def test_height_limits_light_and_range_use_tile_centres_in_xyz(solver):
    document = scene([(0, 0, 0), (2, 0, 2)])
    light = check(document, solver=solver, query='light', range_feet=20)
    assert [2, 0, 2] in light['reached']
    assert [2, 0, 2] not in light['bright']
    assert [2, 0, 2] not in check(document, solver=solver, range_feet=10)['reached']


def test_height_limit_table_rebuilds_for_eye_height_and_closes_floor_seams():
    # At eye height 1, the crossing is exactly the closed edge of the upper tile.
    document = scene([(0, 0, 2), (1, 0, 0)])
    assert [1, 0, 0] not in check(document, origin=(0, 0, 2), solver='height_limits', eye_height=1)['reached']
    higher = check(document, origin=(0, 0, 2), solver='height_limits', eye_height=1.2)
    assert not higher['timing']['preparation_reused']
    assert [1, 0, 0] in higher['reached']


def test_stair_route_climbs_descends_and_obeys_movement_budget():
    document = scene([(0, 0, 0), (1, 0, 0), (2, 0, 2), (3, 0, 2), (0, 0, 2)])
    document['links'] = [{'a': [1, 0, 0], 'b': [2, 0, 2], 'cost_feet': 15}]
    result = check(document, query='movement', destination=(3, 0, 2), range_feet=25)
    assert result['route'] == [[0, 0, 0], [1, 0, 0], [2, 0, 2], [3, 0, 2]]
    assert result['route_cost_feet'] == 25
    assert [0, 0, 2] not in result['reached']  # Same XY does not connect floors.
    short = check(document, query='movement', destination=(3, 0, 2), range_feet=24)
    assert short['route'] == [] and short['route_cost_feet'] is None
    assert [2, 0, 2] in short['reached']
    reverse = check(document, origin=(3, 0, 2), query='movement', destination=(0, 0, 0), range_feet=25)
    assert reverse['route'] == list(reversed(result['route']))
    assert reverse['route_cost_feet'] == 25


def test_shortest_path_uses_cost_not_number_of_transfers():
    document = scene([(0, 0, 0), (1, 0, 0), (0, 0, 2), (1, 0, 2)])
    document['links'] = [{'a': [0, 0, 0], 'b': [0, 0, 2], 'cost_feet': 50},
                         {'a': [1, 0, 0], 'b': [1, 0, 2], 'cost_feet': 10}]
    result = check(document, query='movement', destination=(0, 0, 2))
    assert result['route_cost_feet'] == 20
    assert result['route'] == [[0, 0, 0], [1, 0, 0], [1, 0, 2], [0, 0, 2]]
    assert check(document, query='movement', destination=(0, 0, 0))['route_cost_feet'] == 0


@pytest.mark.parametrize('kind', ['wall', 'window', 'door'])
def test_stair_links_do_not_bypass_intermediate_closed_boundaries(kind):
    document = scene([(0, 0, 0), (2, 0, 2)], [boundary(kind)])
    document['links'] = [{'a': [0, 0, 0], 'b': [2, 0, 2], 'cost_feet': 15}]
    for start, target in [((0, 0, 0), (2, 0, 2)), ((2, 0, 2), (0, 0, 0))]:
        result = check(document, origin=start, query='movement', destination=target)
        assert result['route'] == []
    if kind == 'door':
        document['edges'][0]['open'] = True
        opened = check(document, query='movement', destination=(2, 0, 2))
        assert not opened['timing']['preparation_reused']
        assert opened['route_cost_feet'] == 15
        document['edges'][0]['open'] = False
        assert check(document, query='movement', destination=(2, 0, 2))['route'] == []


def test_missing_stair_landing_disables_transfer_and_restore_reconnects():
    document = scene([(0, 0, 0), (1, 0, 2), (2, 0, 2)])
    document['links'] = [{'a': [0, 0, 0], 'b': [1, 0, 2], 'cost_feet': 15}]
    assert check(document, query='movement', destination=(2, 0, 2))['route_cost_feet'] == 20
    landing = document['floors'].pop(1)
    assert check(document, query='movement', destination=(2, 0, 2))['route'] == []
    document['floors'].append(landing)
    assert check(document, query='movement', destination=(2, 0, 2))['route_cost_feet'] == 20


def test_stair_data_round_trip_keeps_cost_and_ownership():
    document = scene([(0, 0, 0), (1, 0, 2)])
    document['links'] = [{'a': [0, 0, 0], 'b': [1, 0, 2], 'cost_feet': 20, 'connector': 'spiral:0'}]
    document['props'] = [{'x': 0, 'y': 0, 'z': 0, 'asset': 'spiral_stairs', 'rotation': 0, 'connector': 'spiral:0'}]
    saved = client.post('/api/validate', json=document)
    assert saved.status_code == 200
    result = check(saved.json(), query='movement', destination=(1, 0, 2))
    assert result['route_cost_feet'] == 20
    assert saved.json()['links'][0]['connector'] == saved.json()['props'][0]['connector']
    document['links'][0]['cost_feet'] = 0
    assert client.post('/api/validate', json=document).status_code == 422
