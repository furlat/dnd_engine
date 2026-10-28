"""Local sandbox API: uv run python -m uvicorn mapeditor.backend:app --port 8019."""

from dataclasses import dataclass
from time import perf_counter, process_time
from typing import Annotated, Literal

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from mapeditor.solvers import SOLVERS, Geometry, MovementGraph, movement, prepare, prepare_movement
from mapeditor.flat_solvers import FlatGeometry, flat_visibility, prepare_flat

Coordinate = Annotated[int, Field(ge=-64, le=64)]
Height = Annotated[int, Field(ge=0, le=24)]


class Data(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Floor(Data):
    x: Coordinate
    y: Coordinate
    z: Height
    material: str = 'wood'


class Edge(Data):
    x: Coordinate
    y: Coordinate
    z: Height
    side: Literal['east', 'south']
    kind: Literal['wall', 'window', 'door', 'cliff'] = 'wall'
    open: bool = False
    height: Annotated[int, Field(ge=1, le=6)] = 2
    flipped: bool = False  # Artwork owner is the opposite cell; collision plane is unchanged.


class Prop(Data):
    x: float
    y: float
    z: Annotated[float, Field(ge=0, le=24, allow_inf_nan=False)]
    asset: str
    rotation: Annotated[int, Field(ge=0, le=3)] = 0
    connector: str | None = None


class Link(Data):
    a: tuple[Coordinate, Coordinate, Height]
    b: tuple[Coordinate, Coordinate, Height]
    cost_feet: Annotated[float, Field(gt=0, le=1000, allow_inf_nan=False)] | None = None
    connector: str | None = None


class Probe(Data):
    name: str
    point: tuple[Coordinate, Coordinate, Height]


class Document(Data):
    version: Literal[1] = 1
    name: str = 'Untitled'
    floors: list[Floor] = Field(min_length=1, max_length=4096)
    edges: list[Edge] = Field(default_factory=list, max_length=4096)
    props: list[Prop] = Field(default_factory=list, max_length=512)
    links: list[Link] = Field(default_factory=list, max_length=512)
    probes: list[Probe] = Field(default_factory=list, max_length=128)

    @model_validator(mode='after')
    def unique_positions(self):
        floors = {(p.x, p.y, p.z) for p in self.floors}
        if len(floors) != len(self.floors):
            raise ValueError('Duplicate floor XYZ')
        edges = {(p.x, p.y, p.z, p.side) for p in self.edges}
        if len(edges) != len(self.edges):
            raise ValueError('Duplicate boundary at the same height')
        return self


class Request(Data):
    document: Document
    origin: tuple[Coordinate, Coordinate, Height]
    destination: tuple[Coordinate, Coordinate, Height] | None = None
    query: Literal['vision', 'light', 'movement'] = 'vision'
    solver: Literal['shared_xy', 'reference', 'flat_layers', 'floor_gaps', 'ledge_near', 'height_limits', 'height_corners'] = 'shared_xy'
    range_feet: Annotated[float, Field(ge=5, le=500)] = 150
    eye_height: Annotated[float, Field(ge=.1, le=1.9)] = 1.2
    compare: bool = False
    repeats: Annotated[int, Field(ge=1, le=10)] = 1
    ledge_distance: Annotated[float, Field(ge=0, le=20)] = 2.


FLAT_POLICIES = ('flat_layers', 'floor_gaps', 'ledge_near', 'height_limits', 'height_corners')


@dataclass(slots=True)
class PreparedScene:
    document: dict
    eye_height: float
    geometry: Geometry
    flat: FlatGeometry
    walking: MovementGraph | None = None


# One last document only. No visibility answers cached; every probe solves anew.
_prepared_scene: PreparedScene | None = None


def prepared_scene(document: dict, eye_height: float) -> tuple[PreparedScene, bool]:
    global _prepared_scene
    previous = _prepared_scene
    if previous is not None and previous.eye_height == eye_height and previous.document == document:
        return previous, True
    geometry = prepare(document, eye_height)
    result = PreparedScene(document, eye_height, geometry, prepare_flat(geometry, eye_height))
    _prepared_scene = result
    return result, False


app = FastAPI(title='XYZ playground', docs_url='/api/docs')


@app.get('/api/health')
def health():
    return {'status': 'ok', 'solvers': [*SOLVERS, *FLAT_POLICIES], 'production_engine_modified': False}


@app.post('/api/validate')
def validate(document: Document):
    return document


@app.post('/api/probe')
def probe(request: Request):
    started = perf_counter()
    cpu_started = process_time()
    scene, reused = prepared_scene(request.document.model_dump(), request.eye_height)
    geometry = scene.geometry
    if request.origin not in geometry.positions:
        raise HTTPException(422, 'Place the probe on an existing floor at this exact XYZ')
    if request.query == 'movement':
        if request.destination is not None and request.destination not in geometry.positions:
            raise HTTPException(422, 'Place the destination on an existing floor at this exact XYZ')
        if scene.walking is None:
            scene.walking = prepare_movement(geometry)
            reused = False
    prepared = perf_counter()
    origin = np.array(request.origin, dtype=float)
    origin[2] += request.eye_height
    radius = request.range_feet / 5
    approximate = request.solver in FLAT_POLICIES
    samples = []
    route, route_cost = [], None
    for _ in range(request.repeats):
        before = perf_counter()
        if request.query == 'movement':
            visible, route, route_cost = movement(scene.walking, request.origin, radius, request.destination)
        elif approximate:
            visible = flat_visibility(scene.flat, origin, radius, request.eye_height,
                                      request.solver, request.ledge_distance)
        else:
            visible = SOLVERS[request.solver](geometry, origin, radius)
        samples.append((perf_counter() - before) * 1000)
    comparison = None
    if request.compare and request.query != 'movement':
        other = 'reference' if request.solver == 'shared_xy' else 'shared_xy'
        before = perf_counter()
        expected = SOLVERS[other](geometry, origin, radius)
        comparison = {'solver': other, 'solve_ms': (perf_counter() - before) * 1000,
                      'approximate': approximate,
                      'mismatches': [geometry.positions[i] for i in np.flatnonzero(expected != visible)]}
    planar_range = approximate and request.solver not in ('height_limits', 'height_corners')
    distances = np.linalg.norm((geometry.targets - origin)[:, :2] if planar_range
                               else geometry.targets - origin, axis=1)
    reached = [p for p, yes in zip(geometry.positions, visible) if yes]
    bright = ([p for p, yes, d in zip(geometry.positions, visible, distances) if yes and d <= radius / 2]
              if request.query == 'light' else [])
    return {'solver': 'floor_graph' if request.query == 'movement' else request.solver,
            'query': request.query, 'evaluated': geometry.positions, 'reached': reached,
            'bright': bright, 'comparison': comparison, 'route': route, 'route_cost_feet': route_cost,
            'timing': {'prepare_ms': (prepared - started) * 1000,
                       'preparation_reused': reused,
                       'solve_ms': float(np.median(samples)), 'samples_ms': samples,
                       'total_ms': (perf_counter() - started) * 1000,
                       'cpu_ms': (process_time() - cpu_started) * 1000},
            'counts': {'tiles': len(geometry.positions), 'unique_xy': len(geometry.xy),
                       'levels': len(geometry.floors), 'wall_planes': len(geometry.walls),
                       'faces': len(geometry.faces)}}
