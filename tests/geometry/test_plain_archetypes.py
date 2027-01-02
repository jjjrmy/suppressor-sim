"""Watertight manifold checks for synthetic reflex, eccentric, and monocore test shapes."""

import pytest

from ssim.geometry import plain


@pytest.mark.parametrize("name", ["reflex", "eccentric", "monocore"])
def test_synthetic_archetypes_are_watertight_solids(name: str):
    shape = plain.solid(name)
    assert shape.volume() > 0
    assert shape.status().name == "NoError"
    assert shape.num_vert() > 100
