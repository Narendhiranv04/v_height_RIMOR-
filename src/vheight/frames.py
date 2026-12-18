"""Offsets in metres, with vectors represented along the final array axis."""

import numpy as np

SHELF_TO_WORLD = np.array([[0., 1., 0.], [-1., 0., 0.], [0., 0., 1.]])
SHELF_TO_WORLD.setflags(write=False)


def shelf_vector_to_world(vector):
    return np.asarray(vector, dtype=float) @ SHELF_TO_WORLD.T


def world_vector_to_shelf(vector):
    return np.asarray(vector, dtype=float) @ SHELF_TO_WORLD


def base_offset_shelf(pose):
    u, h = pose
    return np.array([u, 0., -h])


def delta_world(pose):
    return shelf_vector_to_world(-base_offset_shelf(pose))


def shift_world(points, pose):
    return np.asarray(points, dtype=float) + delta_world(pose)


def unshift_world(points, pose):
    return np.asarray(points, dtype=float) - delta_world(pose)
