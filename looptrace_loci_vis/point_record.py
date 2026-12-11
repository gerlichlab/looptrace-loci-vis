"""A single point's record in a file on disk."""

import dataclasses
from math import floor
from typing import Union, cast

import numpy as np
from gertils.geometry import ImagePoint3D
from gertils.types import TimepointFrom0 as Timepoint
from gertils.types import TraceIdFrom0 as TraceId

from ._types import FlatPointRecord


@dataclasses.dataclass(frozen=True, kw_only=True)
class PointRecord:
    """Representation of a subpixel localization contextualized by 'placement' within imaging experiment.

    Parameters
    ----------
    trace_id : TraceIdFrom0
        ID of the trace with which the locus spot is associated.
    trace_index : TraceIdFrom0
        The slice of the trace along the first axis of the image the point is
        drawn on.
    region_time : TimepointFrom0
        Regional barcode imaging timepoint.
    timepoint : TimepointFrom0
        Imaging timepoint in from which the point is coming.
    point : ImagePoint3D
        Coordinates of the centroid of the Gaussian fit to the spot image
        pixel data.

    """

    trace_id: TraceId
    trace_index: TraceId
    region_time: Timepoint
    timepoint: Timepoint
    point: ImagePoint3D

    def __post_init__(self) -> None:
        # Checked at runtime, since callers may pass any type despite the annotations.
        bads: dict[str, object] = {}
        if not isinstance(cast("object", self.trace_id), TraceId):
            bads["trace ID"] = self.trace_id
        if not isinstance(cast("object", self.trace_index), TraceId):
            bads["trace index"] = self.trace_index
        if not isinstance(cast("object", self.region_time), Timepoint):
            bads["region index"] = self.region_time
        if not isinstance(cast("object", self.timepoint), Timepoint):
            bads["time index"] = self.timepoint
        if not isinstance(cast("object", self.point), ImagePoint3D):
            bads["point"] = self.point
        if bads:
            messages = "; ".join(
                f"Bad type ({type(v).__name__}) for {k}" for k, v in bads.items()
            )
            raise TypeError(f"Cannot create point record: {messages}")

    def flatten(self) -> FlatPointRecord:
        """Create a simple list of components, as a row of layer data.

        Returns
        -------
        FlatPointRecord

        """
        return [
            self.trace_index.get,
            self.region_time.get,
            self.timepoint.get,
            self.point.z,
            self.point.y,
            self.point.x,
        ]

    def with_nearest_z(self) -> "PointRecord":
        """Move the point to the z slice nearest it.

        Slice i spans z from i - 0.5 to i + 0.5, as looptrace fits a spot on its voxels'
        indices, so the nearest slice is the one that holds the point. A point halfway
        between two slices goes to the upper one.

        Returns
        -------
        PointRecord

        """
        new_z: int = floor(self.point.z + 0.5)
        result: PointRecord = self.with_new_z(new_z)
        return result

    def with_new_z(self, z: int) -> "PointRecord":
        """Replace this instance's point with a copy with updated z.

        Parameters
        ----------
        z : int
            New z-coordinate value.

        Returns
        -------
        PointRecord

        """
        pt = ImagePoint3D(x=self.point.x, y=self.point.y, z=z)
        return dataclasses.replace(self, point=pt)


def expand_along_z(
    r: PointRecord, *, z_max: Union[float, np.float64]
) -> tuple[list[PointRecord], list[bool]]:
    """Create ancillary points from main point.

    Parameters
    ----------
    r : PointRecord
        The record to expand along z-axis.
    z_max : float or float64
        The maximum z-coordinate: the deepest slice to draw the point in, rounded
        down.

    Returns
    -------
    tuple[list of PointRecord, list of bool]
        List of layer data rows to represent the original point in each slice from
        0 to z_max, paired with flag for each row indicating whether it's the
        point's own slice: the slice nearest the point, or z_max for a point whose
        nearest slice is deeper.

    """
    # Checked at runtime, since callers may pass any type despite the annotation.
    # np.float64 is a subclass of float.
    if not isinstance(cast("object", z_max), int | float):
        raise TypeError(f"Bad type for z_max: {type(z_max).__name__}")

    z_top: int = floor(z_max)
    if z_top < 0:
        raise ValueError(f"Max z must be at least 0, not {z_max}")
    # A fit's center can lie beyond the deepest slice, such as at z = 11.6 in a stack of
    # 12, whose nearest slice, 12, is outside the stack. Its star goes on the deepest
    # slice instead. None lies below slice 0, as a point's coordinates are never negative.
    z_center: int = min(int(r.with_nearest_z().point.z), z_top)
    r = r.with_new_z(z_center)

    # Build the records and flags of where the center in z really is.
    predecessors = [(r.with_new_z(i), False) for i in range(z_center)]
    successors = [(r.with_new_z(i), False) for i in range(z_center + 1, z_top + 1)]
    pairs = [*predecessors, (r, True), *successors]
    points = [point for point, _ in pairs]
    center_flags = [is_center for _, is_center in pairs]

    # Each record should give rise to a total of 1 + z_max records, since numbering from 0.
    if len(points) != 1 + z_top:
        raise RuntimeError(
            f"Number of points generated from single spot center isn't as expected! Point={r}, z_max={z_top}, len(points)={len(points)}"
        )
    return points, center_flags
