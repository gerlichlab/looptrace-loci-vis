"""Abstractions related to points parsing"""

import abc
import dataclasses
from collections.abc import Iterable, Sized
from typing import ClassVar, Optional, Protocol

import pandas as pd
from gertils.geometry import ImagePoint3D
from gertils.types import TimepointFrom0 as Timepoint
from gertils.types import TraceIdFrom0 as TraceId

from ._types import PathLike, QCFailReasons
from .point_record import PointRecord


class MappingLike(Sized, Protocol):  # noqa: D101
    @abc.abstractmethod
    def __getitem__(self, key: str, /) -> object: ...

    @abc.abstractmethod
    def __len__(self) -> int: ...


class PointsParser[Input](Protocol):
    """Something capable of parsing a QC-pass or -fail CSV file"""

    @classmethod
    @abc.abstractmethod
    def parse_all_qcpass(cls, data: Input) -> list[PointRecord]: ...  # noqa: D102

    @classmethod
    @abc.abstractmethod
    def parse_all_qcfail(  # noqa: D102
        cls, data: Input
    ) -> list[tuple[PointRecord, QCFailReasons]]: ...


class IterativePointsParser[I1, I2: Sized](PointsParser[I1]):
    """Something that yields records, each of type I2 from value of type I1, to parse QC-pass/-fail points"""

    @classmethod
    @abc.abstractmethod
    def _gen_records(cls, data: I1) -> Iterable[I2]: ...

    @classmethod
    @abc.abstractmethod
    def _parse_single_qcpass_record(cls, record: I2) -> PointRecord: ...

    @classmethod
    @abc.abstractmethod
    def _parse_single_qcfail_record(
        cls, record: I2
    ) -> tuple[PointRecord, QCFailReasons]: ...

    @classmethod
    def parse_all_qcpass(cls, data: I1) -> list[PointRecord]:  # noqa: D102
        return [cls._parse_single_qcpass_record(r) for r in cls._gen_records(data)]

    @classmethod
    def parse_all_qcfail(cls, data: I1) -> list[tuple[PointRecord, QCFailReasons]]:  # noqa: D102
        return [cls._parse_single_qcfail_record(r) for r in cls._gen_records(data)]


@dataclasses.dataclass(frozen=True, kw_only=True)
class PointsColumns:
    """The names of the columns read from a QC pass or fail CSV

    Parameters
    ----------
    trace_id : str
        The trace's ID in the run.
    trace_index : str
        The trace's slice along the first axis of the image.
    ref_timepoint_index : str
        The regional timepoint, counted from 0 within the trace group.
    timepoint_index : str
        The timepoint, counted from 0 among the region's timepoints.
    z, y, x : str
        The center of the spot's fit in its box, in pixels.
    fail_code : str
        The codes of the QC checks the spot fails, in a QC fail CSV only.

    """

    trace_id: str
    trace_index: str
    ref_timepoint_index: str
    timepoint_index: str
    z: str
    y: str
    x: str
    fail_code: str

    def required(self, *, qc_fail: bool) -> tuple[str, ...]:
        """Name the columns a QC pass CSV, or a QC fail one, must have.

        Parameters
        ----------
        qc_fail : bool
            Whether the CSV is a QC fail one, which has the fail codes too.

        Returns
        -------
        tuple of str
            The columns read, in the order looptrace writes them.

        """
        point_columns = (
            self.trace_id,
            self.trace_index,
            self.ref_timepoint_index,
            self.timepoint_index,
            self.z,
            self.y,
            self.x,
        )
        return (*point_columns, self.fail_code) if qc_fail else point_columns


class HeadedTraceTimePointParser(IterativePointsParser[PathLike, MappingLike]):
    """Something capable of parsing a headed CSV of QC-pass/-fail points records, by the column names of looptrace v0.27.0 and later"""

    COLUMNS: ClassVar[PointsColumns] = PointsColumns(
        trace_id="trace_id",
        trace_index="trace_index",
        ref_timepoint_index="ref_timepoint_index",
        timepoint_index="timepoint_index",
        z="z_box_px",
        y="y_box_px",
        x="x_box_px",
        fail_code="fail_code",
    )
    RELEASES: ClassVar[str] = "looptrace v0.27.0 and later"

    @classmethod
    def _gen_records(cls, data: PathLike) -> Iterable[MappingLike]:
        for _, row in pd.read_csv(data).iterrows():
            yield row

    @classmethod
    def _parse_single_qcpass_record(cls, record: MappingLike) -> PointRecord:
        columns = cls.COLUMNS
        # A cell is whatever scalar pandas read, so only int() and float() can tell
        # whether it converts.
        trace_id = TraceId(int(record[columns.trace_id]))  # pyright: ignore[reportArgumentType]
        trace_index = TraceId(int(record[columns.trace_index]))  # pyright: ignore[reportArgumentType]
        region_time = Timepoint(int(record[columns.ref_timepoint_index]))  # pyright: ignore[reportArgumentType]
        timepoint = Timepoint(int(record[columns.timepoint_index]))  # pyright: ignore[reportArgumentType]
        z = float(record[columns.z])  # pyright: ignore[reportArgumentType]
        y = float(record[columns.y])  # pyright: ignore[reportArgumentType]
        x = float(record[columns.x])  # pyright: ignore[reportArgumentType]
        point = ImagePoint3D(z=z, y=y, x=x)
        return PointRecord(
            trace_id=trace_id,
            trace_index=trace_index,
            region_time=region_time,
            timepoint=timepoint,
            point=point,
        )

    @classmethod
    def _parse_single_qcfail_record(
        cls, record: MappingLike
    ) -> tuple[PointRecord, QCFailReasons]:
        """A fail record parses the same as a pass one, just with one additional field for QC fail reasons."""
        pt_rec = cls._parse_single_qcpass_record(record)
        fail_code = record[cls.COLUMNS.fail_code]
        if not isinstance(fail_code, str):
            raise TypeError(
                f"{cls.COLUMNS.fail_code} is not str, but {type(fail_code).__name__}"
            )
        return pt_rec, fail_code


class HeadedTraceTimePointParserBeforeV027(HeadedTraceTimePointParser):
    """Something capable of parsing a headed CSV of QC-pass/-fail points records, by the column names of looptrace before v0.27.0"""

    COLUMNS: ClassVar[PointsColumns] = PointsColumns(
        trace_id="traceId",
        trace_index="traceIndex",
        ref_timepoint_index="regionIndex",
        timepoint_index="timeIndex",
        z="z",
        y="y",
        x="x",
        fail_code="failCode",
    )
    RELEASES: ClassVar[str] = "looptrace before v0.27.0"


# The newest naming first, so that a header with the columns of more than one is read by
# the names looptrace writes now.
HEADED_PARSERS: tuple[type[HeadedTraceTimePointParser], ...] = (
    HeadedTraceTimePointParser,
    HeadedTraceTimePointParserBeforeV027,
)


def choose_headed_parser(
    header: Iterable[str], *, qc_fail: bool
) -> Optional[type[HeadedTraceTimePointParser]]:
    """Choose the parser whose columns are all in the given header, or None if no parser's are.

    Parameters
    ----------
    header : Iterable of str
        The column names of the CSV.
    qc_fail : bool
        Whether the CSV is a QC fail one, which has the fail codes too.

    Returns
    -------
    type of HeadedTraceTimePointParser, or None
        The parser for the naming of looptrace's release that wrote the CSV.

    """
    names: set[str] = set(header)
    for parser in HEADED_PARSERS:
        if names.issuperset(parser.COLUMNS.required(qc_fail=qc_fail)):
            return parser
    return None
