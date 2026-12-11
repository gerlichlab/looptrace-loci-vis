"""Reading locus-specific spots and points data from looptrace for visualisation in napari"""

import csv
import logging
import os
from collections.abc import Iterable
from enum import Enum
from pathlib import Path
from typing import Optional

from expression import Option, Result, identity, result
from expression.collections.seq import choose
from gertils.zarr_tools import read_zarr

from ._const import (
    LOCUS_SPOT_QC_FILTERING_BLOCK_SUFFIX,
    LOCUS_SPOT_VISUALISATION_BLOCK_SUFFIXES,
    PointColor,
)
from ._types import (
    ImageLayer,
    LayerParams,
    PathLike,
    PathOrPaths,
    PointsLayer,
    QCFailReasons,
    Reader,
)
from .point_record import PointRecord, expand_along_z
from .points_parser import (
    HEADED_PARSERS,
    HeadedTraceTimePointParser,
    choose_headed_parser,
)

logger = logging.getLogger(__name__)

# The name of the layer of the locus spots' images; each points layer is named by its QC
# status.
IMAGE_LAYER_NAME = "image"

# The visualisation block's name, in each spelling looptrace has given it, for messages
_VISUALISATION_BLOCK_SUFFIXES_TEXT = " or ".join(
    LOCUS_SPOT_VISUALISATION_BLOCK_SUFFIXES
)


class QCStatus(Enum):
    """Binary classification of QC status"""

    FAIL = "fail"
    PASS = "pass"  # noqa: S105

    @classmethod
    def from_csv_name(cls, fn: str) -> Optional["QCStatus"]:
        """Try to determine CSV status from given name of CSV file."""
        for qc in cls:
            if fn.endswith(qc.filename_extension):
                return qc
        return None

    @classmethod
    def from_csv_path(cls, fp: PathLike) -> Optional["QCStatus"]:
        """Try to determine CSV status from given path of CSV file."""
        return cls.from_csv_name(os.path.basename(fp))  # noqa: PTH119

    @property
    def filename_extension(self) -> str:  # noqa: D102
        return f".qc{self.value}.csv"

    @property
    def layer_name(self) -> str:
        """The name of the layer of points of this QC status"""
        return f"QC {self.value}"


def get_reader(path: PathOrPaths) -> Optional[Reader]:  # noqa: C901, PLR0911, PLR0912
    """Read and display locus-specific spots from looptrace.

    Parameters
    ----------
    path : PathOrPaths
        Path from which to parse layers.

    Returns
    -------
    Reader or None
        A function to create layers from folder path, if folder path is
        parsable.

    Raises
    ------
    RuntimeError
        If collection of QC statuses inferred from files doesn't make sense.

    """
    if isinstance(path, str):
        path = Path(path)
    if not isinstance(path, Path):
        return _do_not_parse(
            path=str(path), why=f"Not a str or Path, but {type(path).__name__}"
        )
    if not path.is_dir():
        return _do_not_parse(path=path, why="Not a folder/directory")

    keyed_paths: dict[str, list[Path]] = _collect_keyed_paths(path)
    # A folder in looptrace's locus spot visualisation block holds the ZARR and, since
    # looptrace v0.24.0, the QC pass/fail CSVs too. Before that, the CSVs were in the
    # same-named folder of the QC filtering block, so they're looked for there only
    # when the folder holds none of its own.
    holds_qc_csvs: bool = any(
        QCStatus.from_csv_path(fp) is not None
        for fps in keyed_paths.values()
        for fp in fps
    )
    if not holds_qc_csvs and _looks_like_nested_block_and_qc_structure(path):
        match _find_qc_filtering_folder(path):  # pyright: ignore[reportMatchNotExhaustive]
            case result.Result(tag="error", error=err_msg):
                why = _hint_at_the_folder_to_drop(path, err_msg)
                return _do_not_parse(path=path, why=why)
            case result.Result(tag="ok", ok=qc_folder):
                for key, files in _collect_keyed_paths(qc_folder).items():
                    keyed_paths.setdefault(key, []).extend(files)

    match list(keyed_paths.items()):
        case [(key, files)]:
            if path.name != key:
                return _do_not_parse(
                    path=path,
                    why=f"Key ({key}) derived from folder contents doesn't match path name ({path.name})",
                )

            path_by_status: dict[QCStatus, Path] = dict(
                choose(
                    lambda fp: Option.of_optional(QCStatus.from_csv_path(fp)).map(  # pyright: ignore[reportArgumentType]
                        lambda status: (status, fp)
                    )
                )(files)
            )
            fail_path: Option[Path] = Option.Nothing()  # pyright: ignore[reportUnknownVariableType]
            pass_path: Option[Path] = Option.Nothing()  # pyright: ignore[reportUnknownVariableType]
            try:
                fail_path = Option.Some(path_by_status.pop(QCStatus.FAIL))
            except KeyError:
                logger.debug("No QC fail CSV found")
            try:
                pass_path = Option.Some(path_by_status.pop(QCStatus.PASS))
            except KeyError:
                logger.debug("No QC pass CSV found")
            if (
                len(path_by_status) != 0
            ):  # after popping out the required key-value pairs
                # This would imply that a status other than PASS or FAIL had been found.
                raise RuntimeError(f"Extra QC status/path pairs! {path_by_status}")
            if fail_path.is_none() and pass_path.is_none():
                # A ZARR alone is no locus-spot folder: there would be no points to show.
                why = _hint_at_the_folder_to_drop(
                    path, f"Neither a QC pass nor a QC fail CSV found for key '{key}'"
                )
                return _do_not_parse(path=path, why=why)
            # A CSV whose header names no column set the plugin reads would fail only
            # once napari has given the folder to this plugin, so the folder is declined
            # here instead, and napari may offer it to other readers.
            for csv_path in (fail_path.to_optional(), pass_path.to_optional()):
                if csv_path is None:
                    continue
                chosen = _choose_parser(csv_path)
                if chosen.is_error():
                    return _do_not_parse(path=path, why=chosen.error)
            # looptrace writes no CSV for a status no spot has, such as QC fail when every
            # spot of the field of view passed. Without a warning, the missing layer would
            # look like that, whatever the reason the CSV is missing.
            for status, csv in ((QCStatus.FAIL, fail_path), (QCStatus.PASS, pass_path)):
                if csv.is_none():
                    logger.warning(
                        "No QC %s CSV, so no layer of QC-%s points: %s",
                        status.value,
                        status.value,
                        path,
                    )
            # Now there should be exactly the single .zarr path remaining.
            match [
                f
                for f in files
                if f not in choose(identity)([fail_path, pass_path])  # pyright: ignore[reportArgumentType]
            ]:
                case [potential_zarr]:
                    if (
                        potential_zarr.suffix != ".zarr"
                        or potential_zarr.name.removesuffix(".zarr") != key
                    ):
                        return _do_not_parse(
                            path=path, why=f"Could not find ZARR for key '{key}'"
                        )

                    def parse(_: PathOrPaths) -> list[ImageLayer | PointsLayer]:
                        image = read_zarr(potential_zarr)
                        image_layer: ImageLayer = (
                            image,
                            {"name": IMAGE_LAYER_NAME},
                            "image",
                        )
                        # The image's axes end in z, y and x, as a point's coordinates
                        # do, so a point is drawn through all the image's z slices.
                        z_max: int = image.shape[-3] - 1

                        def build_points_layer(csv_path: Path) -> PointsLayer:
                            return build_single_file_points_layer(csv_path, z_max=z_max)

                        maybe_layers: list[Option[ImageLayer | PointsLayer]] = [
                            Option.Some(image_layer),
                            fail_path.map(build_points_layer),
                            pass_path.map(build_points_layer),
                        ]
                        return list(choose(identity)(maybe_layers))  # pyright: ignore[reportArgumentType, reportUnknownArgumentType]

                    return parse
                case []:
                    why = _hint_at_the_folder_to_drop(
                        path,
                        "After accounting for spot points' CSVs, no path remains to parse as image data",
                    )
                    return _do_not_parse(path=path, why=why)
                case left_to_match:
                    return _do_not_parse(
                        path=path,
                        why=f"After accounting for spot points' CSVs, expected exactly 1 (ZARR) path left to process, but found {len(left_to_match)}: {left_to_match}",
                    )
        case _:
            return _do_not_parse(
                path=path,
                why=f"Not exactly 1 key, but rather {len(keyed_paths)} keys, were found: {', '.join(keyed_paths.keys())}",
            )


def _collect_keyed_paths(folder: Path) -> dict[str, list[Path]]:
    """Group the ZARR and QC pass/fail CSV paths directly in the given folder by filename prefix."""
    keyed_paths: dict[str, list[Path]] = {}
    for curr_path in folder.iterdir():
        for suffix in (".zarr", *(qc.filename_extension for qc in QCStatus)):
            if not curr_path.name.endswith(suffix):
                continue
            key: str = curr_path.name.removesuffix(suffix)
            if suffix == ".zarr" and curr_path.is_dir():
                logger.debug("Accepting ZARR data folder (%s): %s", key, curr_path)
            elif suffix != ".zarr" and curr_path.is_file():
                logger.debug("Accepting data file (%s): %s", key, curr_path)
            else:
                # Left out, so that the folder is declined for lacking it, rather than
                # accepted and then failing to read, or failing to be probed at all.
                logger.debug(
                    "Ignoring %s: a ZARR must be a folder and a QC CSV a file",
                    curr_path,
                )
                continue
            keyed_paths.setdefault(key, []).append(curr_path)
    return keyed_paths


def _qc_filtering_candidates(folder: Path) -> list[Path]:
    """The same-named folders under a QC filtering block beside the given folder's block.

    One definition, used both to find the CSVs and to say what was found when the
    count is not 1, so a refusal cannot describe a different search than the one
    that ran.
    """
    return [
        block / folder.name
        for block in folder.parent.parent.iterdir()
        if block.name.endswith(LOCUS_SPOT_QC_FILTERING_BLOCK_SUFFIX)
        and (block / folder.name).is_dir()
    ]


def _looks_like_nested_block_and_qc_structure(folder: Path) -> bool:
    return folder.parent.name.endswith(LOCUS_SPOT_VISUALISATION_BLOCK_SUFFIXES)


def _find_qc_filtering_folder(folder: Path) -> Result[Path, str]:
    """Find the same-named folder in the QC filtering block beside the visualisation block holding the given folder."""
    # Deliberately one-directional: visualisation -> QC filtering, never the
    # reverse. The image is what the points are drawn on and what napari orders
    # first, so the visualisation folder is the one to drop, and there is exactly
    # one way to be wrong about it. The mirror search would be the same lines
    # with the suffixes swapped; it is left out so there is one story and one set
    # of failure modes, and a QC filtering folder gets told where to go instead.
    if not _looks_like_nested_block_and_qc_structure(folder):
        return Result.Error(  # pyright: ignore[reportUnknownVariableType]
            f"Folder is not under a visualisation block (suffix {_VISUALISATION_BLOCK_SUFFIXES_TEXT})"
        )
    match _qc_filtering_candidates(folder):
        case [unique_match]:
            return Result.Ok(unique_match)  # pyright: ignore[reportUnknownVariableType]
        case matches:
            return Result.Error(  # pyright: ignore[reportUnknownVariableType]
                f"Not exactly 1 QC filtering folder, but rather {len(matches)}, found for {folder}: {', '.join(map(str, matches))}"
            )


def _hint_at_the_folder_to_drop(folder: Path, basic_reason: str) -> str:
    """Name the folder to drop, when the one dropped is the wrong half of a pair.

    Before looptrace v0.24.0, one field of view's data was split across two blocks:
    the image in ``*_LOCUS_SPOT_VISUALISATION``, and the QC pass/fail CSVs in the
    same-named folder under ``*_LOCUS_SPOT_QC_FILTERING``. Only the visualisation
    folder can be dropped, because only that direction is searched. Since v0.24.0,
    the visualisation folder holds the CSVs as well.

    Without this, both halves refuse with "Not exactly 3 files", which is true of
    either and says nothing about which one to use. That matters most for the QC
    filtering folder, since it is where somebody looking for QC results will
    click first.
    """
    parent: str = folder.parent.name
    maybe_hint: Option[str] = Option.Nothing()  # pyright: ignore[reportUnknownVariableType]
    if parent.endswith(LOCUS_SPOT_QC_FILTERING_BLOCK_SUFFIX):
        maybe_hint = Option.Some(
            "This is the QC filtering folder, which holds only the CSVs; drop the"
            f" '{folder.name}' folder of the {_VISUALISATION_BLOCK_SUFFIXES_TEXT}"
            " block instead, and these CSVs will be picked up from here"
        )
    if parent.endswith(LOCUS_SPOT_VISUALISATION_BLOCK_SUFFIXES):
        candidates: list[Path] = _qc_filtering_candidates(folder)
        found: str = (
            "none does"
            if not candidates
            else f"but {len(candidates)} do: {', '.join(c.parent.name for c in candidates)}"
        )
        maybe_hint = Option.Some(
            "The QC pass/fail CSVs are neither here, where looptrace v0.24.0 and later"
            " publishes them, nor in the QC filtering block, where earlier releases did:"
            f" exactly one {LOCUS_SPOT_QC_FILTERING_BLOCK_SUFFIX} block holding a"
            f" '{folder.name}' folder must sit beside '{parent}', {found}"
        )
    return maybe_hint.map(lambda hint: f"{basic_reason} -- {hint}").default_value(
        basic_reason
    )


def build_single_file_points_layer(path: PathLike, *, z_max: int) -> PointsLayer:
    """Build the points layer of a QC pass or fail CSV.

    Parameters
    ----------
    path : PathLike
        The CSV to read.
    z_max : int
        The deepest z slice of the image the points are drawn on, counted from 0. Each
        point is drawn in each slice from 0 to this one.

    Returns
    -------
    PointsLayer
        The points' data, the parameters to draw them with, and the layer type.

    """
    static_params = {
        "border_width": 0.1,
        "border_width_is_relative": True,
        "n_dimensional": False,
    }

    qc = QCStatus.from_csv_path(path)
    if qc is None:
        _do_not_parse(path=path, why="Could not infer QC status", level=logging.ERROR)
        raise ValueError(
            f"Despite undertaking parse, file from which QC status could not be parsed was encountered: {path}"
        )

    # Determine how to read and display the points layer to be parsed.
    # First, determine the parsing strategy from the column names in the file's header.
    chosen = _choose_parser(path)
    if chosen.is_error():
        raise ValueError(chosen.error)
    parser: type[HeadedTraceTimePointParser] = chosen.ok
    logger.debug("Will parse by the column names of %s: %s", parser.RELEASES, path)
    # Then, read the data the way its QC status calls for, and pick the point color.
    if qc == QCStatus.PASS:
        logger.debug("Will parse as QC-pass: %s", path)
        color = PointColor.GOLDENROD
        point_records, center_flags, extra_meta = records_to_qcpass_layer_data(
            parser.parse_all_qcpass(path), z_max=z_max
        )
    else:
        logger.debug("Will parse as QC-fail: %s", path)
        color = PointColor.DEEP_SKY_BLUE
        point_records, center_flags, extra_meta = records_to_qcfail_layer_data(
            parser.parse_all_qcfail(path), z_max=z_max
        )

    color_meta = {"border_color": color.value, "face_color": color.value}

    if not point_records:
        logger.warning("No data rows parsed, so the points layer is empty: %s", path)
    shape_meta = {"symbol": ["*" if is_center else "o" for is_center in center_flags]}
    params = {
        "name": qc.layer_name,
        **static_params,
        **color_meta,
        **extra_meta,
        **shape_meta,
    }

    return [pt_rec.flatten() for pt_rec in point_records], params, "points"


def records_to_qcpass_layer_data(
    records: list[PointRecord], *, z_max: int
) -> tuple[list[PointRecord], list[bool], LayerParams]:
    """Extend the given records through a z-stack, designate appropriately as central-plane or not."""
    z_top: float = _deepest_slice_to_draw(z_max, (r.point.z for r in records))
    points: list[PointRecord] = []
    center_flags: list[bool] = []
    for rec in records:
        new_points, new_flags = expand_along_z(rec, z_max=z_top)
        points.extend(new_points)
        center_flags.extend(new_flags)
    sizes = [1.5 if is_center else 1.0 for is_center in center_flags]
    return points, center_flags, {"size": sizes}


def records_to_qcfail_layer_data(
    record_qc_pairs: list[tuple[PointRecord, QCFailReasons]], *, z_max: int
) -> tuple[list[PointRecord], list[bool], LayerParams]:
    """Extend the given records through a z-stack, designate appropriately as central-plane or not; also set fail codes text."""
    z_top: float = _deepest_slice_to_draw(
        z_max, (r.point.z for r, _ in record_qc_pairs)
    )
    points: list[PointRecord] = []
    center_flags: list[bool] = []
    codes: list[QCFailReasons] = []
    for rec, qc in record_qc_pairs:
        new_points, new_flags = expand_along_z(rec, z_max=z_top)
        points.extend(new_points)
        center_flags.extend(new_flags)
        codes.extend([qc] * len(new_points))
    params: LayerParams = {
        "size": 0,  # Make the point invisible and just use text.
        "text": {
            "string": "{failCodes}",
            "color": PointColor.DEEP_SKY_BLUE.value,
        },
        "properties": {"failCodes": codes},
    }
    return points, center_flags, params


def _deepest_slice_to_draw(z_max: int, point_zs: Iterable[float]) -> float:
    """The image's deepest z slice, or the deepest point's if that is deeper.

    looptrace writes no point whose center is outside its box, so no point should be
    deeper than the image. Should one be, it is drawn down to its own slice, rather than
    the folder failing to open.
    """
    # A CSV with only its header has no points, so the image's depth alone counts.
    return max([z_max, *point_zs])


def _do_not_parse(*, path: PathLike, why: str, level: int = logging.DEBUG) -> None:
    """Log a message about why a path can't be parsed."""
    logger.log(
        level,
        "%s, cannot be read as looptrace locus-specific points: %s",
        why,
        path,
    )


def _choose_parser(path: PathLike) -> Result[type[HeadedTraceTimePointParser], str]:
    """Choose the parser by the column names in the header of the given QC pass or fail CSV."""
    qc = QCStatus.from_csv_path(path)
    if qc is None:
        return Result.Error(f"Could not infer QC status of {path}")  # pyright: ignore[reportUnknownVariableType]
    try:
        with Path(path).open(newline="", encoding="utf-8") as fh:
            # An empty file has no first row, and so no header.
            first_row: Optional[list[str]] = next(csv.reader(fh), None)
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        return Result.Error(f"Could not read the header of {path}: {error}")  # pyright: ignore[reportUnknownVariableType]
    header: list[str] = first_row or []
    qc_fail: bool = qc == QCStatus.FAIL
    parser = choose_headed_parser(header, qc_fail=qc_fail)
    if parser is None:
        namings = " nor ".join(
            f"the columns of {p.RELEASES} ({', '.join(p.COLUMNS.required(qc_fail=qc_fail))})"
            for p in HEADED_PARSERS
        )
        return Result.Error(  # pyright: ignore[reportUnknownVariableType]
            f"The header of {path} has neither {namings}"
        )
    return Result.Ok(parser)  # pyright: ignore[reportUnknownVariableType]
