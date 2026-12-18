import unittest

import numpy as np

from vheight.frames import (
    SHELF_TO_WORLD, base_offset_shelf, delta_world, shelf_vector_to_world,
    shift_world, unshift_world, world_vector_to_shelf,
)


class FrameTests(unittest.TestCase):
    def test_handedness(self):
        np.testing.assert_array_equal(SHELF_TO_WORLD.T @ SHELF_TO_WORLD, np.eye(3))
        self.assertEqual(np.linalg.det(SHELF_TO_WORLD), 1)

    def test_signs(self):
        np.testing.assert_array_equal(delta_world((0.1, 0)), [0, 0.1, 0])
        np.testing.assert_array_equal(delta_world((0, 0.1)), [0, 0, 0.1])

    def test_roundtrip_and_inverse(self):
        rng = np.random.default_rng(99)
        for pose in rng.uniform(-0.1, 0.1, (100, 2)):
            points = rng.normal(size=(10, 3))
            np.testing.assert_allclose(world_vector_to_shelf(shelf_vector_to_world(points)), points)
            np.testing.assert_allclose(
                world_vector_to_shelf(-delta_world(pose)), base_offset_shelf(pose),
            )
            np.testing.assert_allclose(unshift_world(shift_world(points, pose), pose), points, atol=1e-15)

    def test_composition(self):
        rng = np.random.default_rng(100)
        for first, second in rng.uniform(-0.1, 0.1, (100, 2, 2)):
            points = rng.normal(size=(10, 3))
            np.testing.assert_allclose(
                shift_world(shift_world(points, first), second),
                shift_world(points, first + second), atol=1e-15,
            )
