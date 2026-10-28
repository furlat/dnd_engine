"""Coordinate meanings shared by data owners; no map or solver dependency.

World positions identify a support, in five-foot steps. Planar positions also
describe local offsets and directions; projecting a world position does not
identify a unique support. Physical placement bands retain their own meaning.
"""

WorldPosition = tuple[int, int, int]
PlanarPosition = tuple[int, int]
