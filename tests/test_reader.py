"""Tests for which dragged folders the reader accepts, and where it finds the files for the layers."""

import logging
from enum import Enum
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import pytest
import zarr

import looptrace_loci_vis
from looptrace_loci_vis._const import (
    LOCUS_SPOT_QC_FILTERING_BLOCK_SUFFIX as QC_FILTERING_BLOCK_SUFFIX,
)
from looptrace_loci_vis._const import (
    LOCUS_SPOT_VISUALISATION_BLOCK_SUFFIXES as VISUALISATION_BLOCK_SUFFIXES,
)
from looptrace_loci_vis._const import PointColor
from looptrace_loci_vis._types import LayerParams
from looptrace_loci_vis.reader import QCStatus, get_reader

# looptrace spells the block the British way before v0.27.0, and the US way since.
VISUALISATION_BLOCK = "B19_LOCUS_SPOT_VISUALISATION"
VISUALIZATION_BLOCK = "B19_LOCUS_SPOT_VISUALIZATION"
QC_FILTERING_BLOCK = "B17_LOCUS_SPOT_QC_FILTERING"

# Before looptrace v0.24.0, the folder name is <fov>__<region name>, and just <fov>__
# when the region has no name.
KEYS = ["P0001__Chr2a", "P0001__"]
# From looptrace v0.24.0, the folder name is <fov>, and <fov>.TG_<group> for a trace group.
CURRENT_KEYS = ["P0001", "P0001.TG_g"]


class Naming(Enum):
    """The column names of the QC pass/fail CSVs, by the looptrace releases that write them"""

    BEFORE_V0_27 = "before-v0.27.0"
    SINCE_V0_27 = "since-v0.27.0"

    def header(self, status: QCStatus) -> str:
        """The header of a CSV of the given QC status"""
        columns: str
        fail_code: str
        match self:
            case Naming.BEFORE_V0_27:
                columns = "regionTime,traceId,locusTime,traceIndex,regionIndex,timeIndex,z,y,x"
                fail_code = "failCode"
            case Naming.SINCE_V0_27:
                columns = "ref_timepoint,trace_id,timepoint,trace_index,ref_timepoint_index,timepoint_index,z_box_px,y_box_px,x_box_px"
                fail_code = "fail_code"
        return f"{columns},{fail_code}" if status == QCStatus.FAIL else columns

    @property
    def block(self) -> str:
        """The block that holds a field of view's folder, in the releases that write this naming"""
        return (
            VISUALISATION_BLOCK if self == Naming.BEFORE_V0_27 else VISUALIZATION_BLOCK
        )


# The values of the columns read differ from each other, and from those of the columns
# beside them that aren't read (the regional timepoint, the trace ID and the timepoint),
# so that a column read in place of another shows.
CSV_ROWS = {
    QCStatus.PASS: ["83,7,1,1,2,0,8.2,16.7,8.7", "83,7,5,1,2,3,9.0,15.0,10.5"],
    QCStatus.FAIL: ["83,7,3,1,2,1,9.7,15.8,8.8,R S"],
}

# trace, regional timepoint, timepoint, z, y, x: as many of each as the points need
IMAGE_SHAPE = (2, 3, 4, 12, 24, 24)


def write_zarr(
    folder: Path,
    key: str,
    *,
    zarr_format: Literal[2, 3] = 2,
    trace_ids: object = None,
    n_traces: int = IMAGE_SHAPE[0],
) -> None:
    """Write the image as looptrace publishes it: a ZARR array inside a folder that is a ZARR group.

    The store is in the given zarr format, 2 unless told otherwise. Given trace IDs,
    the array names them as its trace_ids.
    """
    root = zarr.open_group(str(folder), mode="a", zarr_format=zarr_format)
    array = root.zeros(
        name=f"{key}.zarr", shape=(n_traces, *IMAGE_SHAPE[1:]), dtype="uint16"
    )
    if trace_ids is not None:
        array.attrs["trace_ids"] = cast("Any", trace_ids)


def write_csv_lines(
    folder: Path,
    key: str,
    status: QCStatus,
    *,
    naming: Naming = Naming.SINCE_V0_27,
) -> None:
    lines = [naming.header(status), *CSV_ROWS[status]]
    (folder / f"{key}.qc{status.value}.csv").write_text("\n".join(lines) + "\n")


def write_zarr_with_array_at_0(
    folder: Path,
    key: str,
    *,
    zarr_format: Literal[2, 3],
    trace_ids: object = None,
    n_traces: int = IMAGE_SHAPE[0],
) -> None:
    """Write the image as a ZARR group whose array is its member ``0``, the other layout read."""
    group = zarr.open_group(
        str(folder / f"{key}.zarr"), mode="a", zarr_format=zarr_format
    )
    array = group.zeros(name="0", shape=(n_traces, *IMAGE_SHAPE[1:]), dtype="uint16")
    if trace_ids is not None:
        array.attrs["trace_ids"] = cast("Any", trace_ids)


def write_csvs(folder: Path, key: str, *, naming: Naming = Naming.SINCE_V0_27) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    write_csv_lines(folder=folder, key=key, status=QCStatus.PASS, naming=naming)
    write_csv_lines(folder=folder, key=key, status=QCStatus.FAIL, naming=naming)


def get_expected_layer_types(qc_statuses: list[QCStatus]) -> list[str]:
    points_layer_names: list[str]
    if qc_statuses == []:
        points_layer_names = []
    elif qc_statuses in ([QCStatus.PASS], [QCStatus.FAIL]):
        points_layer_names = ["points"]
    elif len(qc_statuses) == 2 and set(qc_statuses) == {QCStatus.PASS, QCStatus.FAIL}:  # noqa: PLR2004
        points_layer_names = ["points", "points"]
    else:
        raise ValueError(f"Unexpected QC statuses: {qc_statuses}")
    return ["image", *points_layer_names]


@pytest.mark.parametrize("block", [VISUALISATION_BLOCK, VISUALIZATION_BLOCK])
@pytest.mark.parametrize("key", KEYS)
def test_visualisation_with_no_qc_filtering_folder_is_not_read(
    tmp_path: Path, key: str, block: str, caplog: pytest.LogCaptureFixture
):
    dragged = tmp_path / block / key
    write_zarr(dragged, key)

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    exp_msg = f"Not exactly 1 QC filtering folder, but rather 0, found for {dragged}"
    assert exp_msg in caplog.text


@pytest.mark.parametrize("zarr_format", [2, 3])
@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize(
    "fail_statuses_to_write",
    [[QCStatus.PASS], [QCStatus.FAIL], [QCStatus.PASS, QCStatus.FAIL]],
    ids=["pass-only", "fail-only", "pass-and-fail"],
)
def test_visualisation_folder_with_csvs_from_qc_filtering_block_is_read(
    tmp_path: Path,
    key: str,
    fail_statuses_to_write: list[QCStatus],
    zarr_format: Literal[2, 3],
):
    dragged = tmp_path / VISUALISATION_BLOCK / key
    write_zarr(dragged, key, zarr_format=zarr_format)
    qc_filtering_block_folder = tmp_path / QC_FILTERING_BLOCK / key
    qc_filtering_block_folder.mkdir(parents=True, exist_ok=True)
    for qc_status in fail_statuses_to_write:
        write_csv_lines(
            folder=qc_filtering_block_folder,
            key=key,
            status=qc_status,
            naming=Naming.BEFORE_V0_27,
        )

    reader = get_reader(dragged)

    assert reader is not None
    layers = reader(dragged)
    expected_layer_types = get_expected_layer_types(fail_statuses_to_write)
    assert [layer_type for _, _, layer_type in layers] == expected_layer_types


@pytest.mark.parametrize("naming", list(Naming))
@pytest.mark.parametrize("zarr_format", [2, 3])
@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize(
    "fail_statuses_to_write",
    [[QCStatus.PASS], [QCStatus.FAIL], [QCStatus.PASS, QCStatus.FAIL]],
    ids=["pass-only", "fail-only", "pass-and-fail"],
)
def test_folder_directly_containing_zarr_any_nonempty_subset_of_expected_csvs_is_read(
    tmp_path: Path,
    key: str,
    fail_statuses_to_write: list[QCStatus],
    zarr_format: Literal[2, 3],
    naming: Naming,
):
    dragged = tmp_path / key
    write_zarr(dragged, key, zarr_format=zarr_format)
    for qc_status in fail_statuses_to_write:
        write_csv_lines(folder=dragged, key=key, status=qc_status, naming=naming)

    reader = get_reader(dragged)

    assert reader is not None
    layers = reader(dragged)
    expected_layer_types = get_expected_layer_types(fail_statuses_to_write)
    assert [layer_type for _, _, layer_type in layers] == expected_layer_types


@pytest.mark.parametrize("naming", list(Naming))
@pytest.mark.parametrize("key", CURRENT_KEYS)
@pytest.mark.parametrize(
    "statuses_to_write",
    [[QCStatus.PASS], [QCStatus.FAIL], [QCStatus.PASS, QCStatus.FAIL]],
    ids=["pass-only", "fail-only", "pass-and-fail"],
)
def test_visualisation_folder_holding_its_own_csvs_is_read(
    tmp_path: Path, key: str, statuses_to_write: list[QCStatus], naming: Naming
):
    """From looptrace v0.24.0, the CSVs are beside the ZARR, and the QC filtering block holds no folder per field of view."""
    dragged = tmp_path / naming.block / key
    write_zarr(dragged, key)
    for qc_status in statuses_to_write:
        write_csv_lines(folder=dragged, key=key, status=qc_status, naming=naming)
    qc_filtering_block = tmp_path / QC_FILTERING_BLOCK
    qc_filtering_block.mkdir()
    (qc_filtering_block / "run.traces.enriched.filtered.csv").write_text("traceId\n")

    reader = get_reader(dragged)

    assert reader is not None
    layers = reader(dragged)
    expected_layer_types = get_expected_layer_types(statuses_to_write)
    assert [layer_type for _, _, layer_type in layers] == expected_layer_types


def test_visualisation_folder_holding_its_own_csvs_takes_no_csvs_from_qc_filtering_block(
    tmp_path: Path,
):
    """The folder's own CSVs are what it shows, even beside a QC filtering folder of the same name."""
    dragged = tmp_path / VISUALISATION_BLOCK / "P0001"
    write_zarr(dragged, "P0001")
    write_csv_lines(
        folder=dragged, key="P0001", status=QCStatus.PASS, naming=Naming.BEFORE_V0_27
    )
    write_csvs(
        tmp_path / QC_FILTERING_BLOCK / "P0001", "P0001", naming=Naming.BEFORE_V0_27
    )

    reader = get_reader(dragged)

    assert reader is not None
    layers = reader(dragged)
    assert [layer_type for _, _, layer_type in layers] == ["image", "points"]


@pytest.mark.parametrize("missing", [QCStatus.PASS, QCStatus.FAIL])
def test_a_missing_csv_is_warned_about(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, missing: QCStatus
):
    """Without the warning, a missing layer looks just like a field of view with no spots of that status."""
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001")
    present = QCStatus.PASS if missing == QCStatus.FAIL else QCStatus.FAIL
    write_csv_lines(folder=dragged, key="P0001", status=present)

    with caplog.at_level(logging.WARNING):
        reader = get_reader(dragged)

    assert reader is not None
    assert f"No QC {missing.value} CSV" in caplog.text
    assert str(dragged) in caplog.text


@pytest.mark.parametrize("block", [None, VISUALISATION_BLOCK, VISUALIZATION_BLOCK])
def test_folder_with_a_zarr_and_no_csv_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, block: str | None
):
    """A ZARR alone gives no points to show, and may well be another plugin's to read."""
    dragged = tmp_path / "P0001" if block is None else tmp_path / block / "P0001"
    write_zarr(dragged, "P0001")
    # Even a same-named QC filtering folder doesn't help if it holds no CSV.
    (tmp_path / QC_FILTERING_BLOCK / "P0001").mkdir(parents=True)

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    assert "Neither a QC pass nor a QC fail CSV found for key 'P0001'" in caplog.text
    # A folder that's refused isn't warned about, as napari may ask about any folder.
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize("zarr_format", [2, 3])
def test_zarr_holding_its_array_at_0_is_read(
    tmp_path: Path, zarr_format: Literal[2, 3]
):
    dragged = tmp_path / "P0001"
    write_zarr_with_array_at_0(dragged, "P0001", zarr_format=zarr_format)
    write_csvs(dragged, "P0001")

    reader = get_reader(dragged)

    assert reader is not None
    layers = reader(dragged)
    assert [layer_type for _, _, layer_type in layers] == ["image", "points", "points"]
    image_layer = layers[0]
    assert image_layer[2] == "image"
    assert image_layer[0].shape == IMAGE_SHAPE


@pytest.mark.parametrize("naming", list(Naming))
@pytest.mark.parametrize("empty_status", ["pass", "fail"])
def test_qc_csv_with_only_its_header_gives_an_empty_points_layer(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    empty_status: str,
    naming: Naming,
):
    """A field of view where every spot passed QC, or every spot failed, has a CSV with no rows."""
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001")
    write_csvs(dragged, "P0001", naming=naming)
    empty_csv = dragged / f"P0001.qc{empty_status}.csv"
    header = empty_csv.read_text().splitlines()[0]
    empty_csv.write_text(header + "\n")

    reader = get_reader(dragged)

    assert reader is not None
    with caplog.at_level(logging.WARNING):
        layers = reader(dragged)
    assert [layer_type for _, _, layer_type in layers] == ["image", "points", "points"]
    # The reader gives the QC-fail layer before the QC-pass one.
    _, (failures, _, _), (successes, _, _) = layers
    assert (len(failures) == 0) == (empty_status == "fail")
    assert (len(successes) == 0) == (empty_status == "pass")
    assert str(empty_csv) in caplog.text


def test_folder_whose_zarr_is_a_file_is_refused(tmp_path: Path):
    """get_reader is how napari asks whether the plugin reads a path, so it should decline, not fail."""
    dragged = tmp_path / "P0001"
    write_csvs(dragged, "P0001")
    (dragged / "P0001.zarr").write_bytes(b"not a ZARR store")

    assert get_reader(dragged) is None


def test_qc_csv_that_is_a_folder_is_left_out_like_a_missing_one(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    """Not a CSV, so it gives no layer; the other CSV still does, as for a missing CSV."""
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001")
    write_csvs(dragged, "P0001")
    csv = dragged / "P0001.qcpass.csv"
    csv.unlink()
    csv.mkdir()

    with caplog.at_level(logging.WARNING):
        reader = get_reader(dragged)

    assert reader is not None
    assert [layer_type for _, _, layer_type in reader(dragged)] == ["image", "points"]
    assert "No QC pass CSV" in caplog.text


def test_visualisation_folder_without_same_named_qc_filtering_folder_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    dragged = tmp_path / VISUALISATION_BLOCK / "P0001__Chr2a"
    write_zarr(dragged, "P0001__Chr2a")
    write_csvs(
        tmp_path / QC_FILTERING_BLOCK / "P0002__Chr2a",
        "P0002__Chr2a",
        naming=Naming.BEFORE_V0_27,
    )

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    exp_msg = f"Not exactly 1 QC filtering folder, but rather 0, found for {dragged}"
    assert exp_msg in caplog.text


def test_qc_filtering_folder_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    write_zarr(tmp_path / VISUALISATION_BLOCK / "P0001__Chr2a", "P0001__Chr2a")
    dragged = tmp_path / QC_FILTERING_BLOCK / "P0001__Chr2a"
    write_csvs(dragged, "P0001__Chr2a", naming=Naming.BEFORE_V0_27)

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    exp_msg = (
        "After accounting for spot points' CSVs, no path remains to parse as image data"
    )
    assert exp_msg in caplog.text


def test_refusing_the_qc_filtering_folder_names_the_one_to_drop(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    """The likeliest mistake, so the refusal should not merely count files.

    Somebody looking for QC results clicks the QC filtering block first, and both
    halves of the pair refuse with "Not exactly 3 files" -- true of either, and
    no help in choosing.
    """
    write_zarr(tmp_path / VISUALISATION_BLOCK / "P0001__Chr2a", "P0001__Chr2a")
    dragged = tmp_path / QC_FILTERING_BLOCK / "P0001__Chr2a"
    write_csvs(dragged, "P0001__Chr2a", naming=Naming.BEFORE_V0_27)

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    # Runs that publish the CSVs in the QC filtering block spell the visualisation
    # block the British way, but the hint names the block by both spellings.
    for suffix in VISUALISATION_BLOCK_SUFFIXES:
        assert suffix in caplog.text
    assert "P0001__Chr2a' folder of the" in caplog.text


@pytest.mark.parametrize("block", [VISUALISATION_BLOCK, VISUALIZATION_BLOCK])
def test_refusing_a_visualisation_folder_says_the_qc_block_is_missing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, block: str
):
    """The other half: the search happened and found nothing, which the refusal should say."""
    dragged = tmp_path / block / "P0001__Chr2a"
    write_zarr(dragged, "P0001__Chr2a")

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    assert QC_FILTERING_BLOCK_SUFFIX in caplog.text
    assert "none does" in caplog.text


def test_refusal_counts_the_qc_blocks_it_actually_found(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    """Saying none was found would be false when several were; the message shares the search."""
    dragged = tmp_path / VISUALISATION_BLOCK / "P0001__Chr2a"
    write_zarr(dragged, "P0001__Chr2a")
    for block in ("B17_LOCUS_SPOT_QC_FILTERING", "B18_LOCUS_SPOT_QC_FILTERING"):
        write_csvs(
            tmp_path / block / "P0001__Chr2a",
            "P0001__Chr2a",
            naming=Naming.BEFORE_V0_27,
        )

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    assert "but 2 do" in caplog.text
    assert "B17_LOCUS_SPOT_QC_FILTERING" in caplog.text
    assert "B18_LOCUS_SPOT_QC_FILTERING" in caplog.text


def test_qc_filtering_block_is_not_searched_from_outside_visualisation_block(
    tmp_path: Path,
):
    dragged = tmp_path / "copied" / "P0001__Chr2a"
    write_zarr(dragged, "P0001__Chr2a")
    write_csvs(
        tmp_path / QC_FILTERING_BLOCK / "P0001__Chr2a",
        "P0001__Chr2a",
        naming=Naming.BEFORE_V0_27,
    )

    assert get_reader(dragged) is None


def test_more_than_one_qc_filtering_block_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    dragged = tmp_path / VISUALISATION_BLOCK / "P0001__Chr2a"
    write_zarr(dragged, "P0001__Chr2a")
    csv_folder_1 = tmp_path / "B17_LOCUS_SPOT_QC_FILTERING" / "P0001__Chr2a"
    csv_folder_2 = tmp_path / "B18_LOCUS_SPOT_QC_FILTERING" / "P0001__Chr2a"
    write_csvs(csv_folder_1, "P0001__Chr2a", naming=Naming.BEFORE_V0_27)
    write_csvs(csv_folder_2, "P0001__Chr2a", naming=Naming.BEFORE_V0_27)

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    exp_msg = f"Not exactly 1 QC filtering folder, but rather 2, found for {dragged}:"
    assert exp_msg in caplog.text
    assert str(csv_folder_1) in caplog.text
    assert str(csv_folder_2) in caplog.text


def test_points_are_outlined_by_the_names_napari_uses_since_0_5(tmp_path: Path):
    # napari 0.5 renamed the Points layer's edge_* arguments to border_*, and refuses the old ones since.
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001")
    write_csvs(dragged, "P0001")

    reader = get_reader(dragged)

    assert reader is not None
    for _, params, layer_type in reader(dragged):
        if layer_type != "points":
            continue
        assert {"border_width", "border_width_is_relative", "border_color"} <= set(
            params
        )
        assert not any(name.startswith("edge_") for name in params)


# The z slices a point is drawn in: all the image's, though the deepest point is in slice 10
Z_SLICES = range(IMAGE_SHAPE[-3])


def through_z(
    trace: int, region: int, time: int, y: float, x: float
) -> list[list[float]]:
    """The rows of a point, one per z slice, as the reader gives them."""
    return [[trace, region, time, z, y, x] for z in Z_SLICES]


@pytest.mark.parametrize("with_qcfail", [False, True], ids=["no-qcfail", "qcfail"])
@pytest.mark.parametrize("naming", list(Naming))
def test_points_are_read_by_the_column_names_of_their_release(
    tmp_path: Path,
    naming: Naming,
    with_qcfail: bool,  # noqa: FBT001
):
    """A folder as each release lays it out, with and without the QC fail CSV that looptrace leaves out when no spot fails."""
    dragged = tmp_path / naming.block / "P0001"
    write_zarr(dragged, "P0001", zarr_format=3)
    write_csv_lines(dragged, "P0001", QCStatus.PASS, naming=naming)
    if with_qcfail:
        write_csv_lines(dragged, "P0001", QCStatus.FAIL, naming=naming)

    reader = get_reader(dragged)

    assert reader is not None
    layers = reader(dragged)
    assert [layer_type for _, _, layer_type in layers] == (
        ["image", "points", "points"] if with_qcfail else ["image", "points"]
    )
    assert [params["name"] for _, params, _ in layers] == (
        ["image", "QC fail", "QC pass"] if with_qcfail else ["image", "QC pass"]
    )
    (image, _, _), *fail_layers, (passes, pass_params, _) = layers
    assert isinstance(image, np.ndarray)
    assert image.shape == IMAGE_SHAPE

    # The QC pass points: a star in the slice nearest the fit's center, and a smaller
    # circle in each other slice.
    exp_passes = [*through_z(1, 2, 0, 16.7, 8.7), *through_z(1, 2, 3, 15.0, 10.5)]
    assert passes == [pytest.approx(row) for row in exp_passes]
    exp_centers = [z == 8 for z in Z_SLICES] + [z == 9 for z in Z_SLICES]  # noqa: PLR2004
    assert pass_params["symbol"] == ["*" if c else "o" for c in exp_centers]
    assert pass_params["size"] == [1.5 if c else 1.0 for c in exp_centers]
    assert pass_params["face_color"] == PointColor.GOLDENROD.value

    if with_qcfail:
        [(failures, fail_params, _)] = fail_layers
        assert failures == [pytest.approx(row) for row in through_z(1, 2, 1, 15.8, 8.8)]
        # 9.7 is nearest slice 10.
        assert fail_params["symbol"] == ["*" if z == 10 else "o" for z in Z_SLICES]  # noqa: PLR2004
        # The fail codes are shown as text, as they are in the file, in each slice.
        assert fail_params["properties"] == {"failCodes": ["R S"] * len(Z_SLICES)}
        assert fail_params["text"] == {
            "string": "{failCodes}",
            "color": PointColor.DEEP_SKY_BLUE.value,
        }
        assert fail_params["face_color"] == PointColor.DEEP_SKY_BLUE.value


@pytest.mark.parametrize(
    ("status", "content"),
    [
        # The CSVs looptrace wrote before the plugin's v0.3.0, which the plugin can't read
        (QCStatus.PASS, "0,1,5.81,19.47,12.17\n0,2,4.12,16.83,16.21\n"),
        (QCStatus.PASS, ""),
        # Some of each naming's columns, but not all of either's
        (
            QCStatus.PASS,
            "traceIndex,regionIndex,timeIndex,z_box_px,y_box_px,x_box_px\n1,2,0,8,16,8\n",
        ),
        # A QC fail CSV without its fail codes
        (QCStatus.FAIL, Naming.SINCE_V0_27.header(QCStatus.PASS) + "\n"),
        (QCStatus.FAIL, Naming.BEFORE_V0_27.header(QCStatus.PASS) + "\n"),
    ],
    ids=[
        "headerless",
        "empty",
        "mixed-namings",
        "qcfail-without-fail-code",
        "qcfail-without-failCode",
    ],
)
def test_folder_with_a_csv_whose_header_the_plugin_cannot_read_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, status: QCStatus, content: str
):
    """get_reader is how napari asks whether the plugin reads a path, so it should decline, not fail once given the folder."""
    dragged = tmp_path / VISUALIZATION_BLOCK / "P0001"
    write_zarr(dragged, "P0001")
    write_csvs(dragged, "P0001")
    unreadable = dragged / f"P0001.qc{status.value}.csv"
    unreadable.write_text(content)

    with caplog.at_level(logging.DEBUG):
        assert get_reader(dragged) is None
    assert f"The header of {unreadable} has neither the columns of" in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_the_bundled_example_is_read():
    """The example folder is one field of view as the newest looptrace publishes it."""
    example = Path(looptrace_loci_vis.__file__).parent / "examples" / "P0001"

    reader = get_reader(example)

    assert reader is not None
    layers = reader(example)
    assert [layer_type for _, _, layer_type in layers] == ["image", "points", "points"]
    assert [params["name"] for _, params, _ in layers] == [
        "image",
        "QC fail",
        "QC pass",
    ]
    (image, _, _), (failures, fail_params, _), (passes, pass_params, _) = layers
    assert isinstance(image, np.ndarray)
    assert image.shape == (2, 1, 4, 12, 24, 24)
    # The array names its traces, 4 and 9, and each point is on its trace's slice.
    assert {row[0] for row in stars(passes, pass_params)} == {0, 1}
    assert {row[0] for row in stars(failures, fail_params)} == {0, 1}
    # 4 spots of each status, each a star in the slice of its center, and drawn in each of
    # the 12 slices
    assert cast("list[str]", pass_params["symbol"]).count("*") == 4  # noqa: PLR2004
    assert cast("list[str]", fail_params["symbol"]).count("*") == 4  # noqa: PLR2004
    assert len(passes) == len(failures) == 4 * 12
    fail_codes = cast("dict[str, list[str]]", fail_params["properties"])["failCodes"]
    assert set(fail_codes) == {"S", "R", "xy z", "nxy"}


@pytest.mark.parametrize("status", [QCStatus.PASS, QCStatus.FAIL])
@pytest.mark.parametrize(
    ("z", "star_slice"),
    [
        (3.2, 3),
        (3.7, 4),
        # Halfway between two slices goes to the upper one, not to the even one.
        (3.5, 4),
        (4.5, 5),
        # The image's edges: its 12 slices are 0 to 11. Below the image, z would be
        # negative, which a point's coordinates never are.
        (0.3, 0),
        # Beyond the deepest slice: that slice.
        (11.6, 11),
        (13.5, 11),
    ],
)
def test_a_point_is_starred_in_the_slice_nearest_it_and_drawn_in_every_slice(
    tmp_path: Path, status: QCStatus, z: float, star_slice: int
):
    """Slice i spans z from i - 0.5 to i + 0.5, as looptrace fits on the voxels' indices."""
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001")
    header = Naming.SINCE_V0_27.header(status)
    row = f"83,7,1,1,2,0,{z},16.7,8.7" + (",O" if status == QCStatus.FAIL else "")
    (dragged / f"P0001.qc{status.value}.csv").write_text(f"{header}\n{row}\n")

    reader = get_reader(dragged)

    assert reader is not None
    [_, (points, params, _)] = reader(dragged)
    assert points == [pytest.approx(row) for row in through_z(1, 2, 0, 16.7, 8.7)]
    assert params["symbol"] == ["*" if i == star_slice else "o" for i in Z_SLICES]


# The traces of the image's slices along its first axis, in slice order
TRACE_IDS = [10, 20, 30]


def write_points(
    folder: Path,
    status: QCStatus,
    rows: list[tuple[int, int, float]],
    *,
    naming: Naming = Naming.SINCE_V0_27,
) -> None:
    """Write the CSV of the given status, a point for each trace ID, trace index and z."""
    code = ",R" if status == QCStatus.FAIL else ""
    lines = [
        naming.header(status),
        *(
            f"83,{trace_id},1,{trace_index},2,0,{z},16.7,8.7{code}"
            for trace_id, trace_index, z in rows
        ),
    ]
    (folder / f"P0001.qc{status.value}.csv").write_text("\n".join(lines) + "\n")


def stars(points: object, params: LayerParams) -> list[list[float]]:
    """The rows of the points' stars: one for each point, in the slice nearest it."""
    return [
        row
        for row, symbol in zip(
            cast("list[list[float]]", points),
            cast("list[str]", params["symbol"]),
            strict=True,
        )
        if symbol == "*"
    ]


def star(trace_slice: int, z: int) -> list[float]:
    """A star's row: the trace's slice, the regional timepoint and timepoint, z, y and x."""
    return [trace_slice, 2, 0, z, 16.7, 8.7]


def warnings_in(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize("array_at_0", [False, True], ids=["array", "array-at-0"])
@pytest.mark.parametrize("zarr_format", [2, 3])
@pytest.mark.parametrize("naming", list(Naming))
def test_each_point_is_placed_on_the_slice_of_its_trace_id(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    naming: Naming,
    zarr_format: Literal[2, 3],
    array_at_0: bool,  # noqa: FBT001
):
    """As looptrace writes the files from v0.27.0: trace 30's trace index is its slice, 2, though trace 20 has no QC pass point."""
    dragged = tmp_path / "P0001"
    if array_at_0:
        write_zarr_with_array_at_0(
            dragged,
            "P0001",
            zarr_format=zarr_format,
            trace_ids=TRACE_IDS,
            n_traces=len(TRACE_IDS),
        )
    else:
        write_zarr(
            dragged,
            "P0001",
            zarr_format=zarr_format,
            trace_ids=TRACE_IDS,
            n_traces=len(TRACE_IDS),
        )
    write_points(dragged, QCStatus.PASS, [(10, 0, 3.0), (30, 2, 5.0)], naming=naming)
    write_points(dragged, QCStatus.FAIL, [(20, 1, 4.0)], naming=naming)

    reader = get_reader(dragged)

    assert reader is not None
    caplog.clear()
    with caplog.at_level(logging.INFO):
        _, (failures, fail_params, _), (passes, pass_params, _) = reader(dragged)
    assert stars(passes, pass_params) == [star(0, 3), star(2, 5)]
    assert stars(failures, fail_params) == [star(1, 4)]
    assert not warnings_in(caplog)
    assert "trace_ids" not in caplog.text


def test_a_trace_index_counted_in_its_file_alone_gives_way_to_the_trace_id(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    """As looptrace counted the trace index before v0.27.0: trace 30 is the second trace with a QC pass point."""
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001", trace_ids=TRACE_IDS, n_traces=len(TRACE_IDS))
    write_points(dragged, QCStatus.PASS, [(10, 0, 3.0), (30, 1, 5.0)])
    write_points(dragged, QCStatus.FAIL, [(20, 0, 4.0)])

    reader = get_reader(dragged)

    assert reader is not None
    caplog.clear()
    with caplog.at_level(logging.INFO):
        _, (failures, fail_params, _), (passes, pass_params, _) = reader(dragged)
    assert stars(passes, pass_params) == [star(0, 3), star(2, 5)]
    assert stars(failures, fail_params) == [star(1, 4)]
    # One warning for each file
    moved = (
        "rows name a trace index other than the slice of their trace ID in the image's"
        " trace_ids, so they are placed on that slice"
    )
    assert warnings_in(caplog) == [
        f"1 of 1 {moved}: {dragged / 'P0001.qcfail.csv'}",
        f"1 of 2 {moved}: {dragged / 'P0001.qcpass.csv'}",
    ]


@pytest.mark.parametrize("status", [QCStatus.PASS, QCStatus.FAIL])
def test_a_row_whose_trace_id_the_image_lacks_is_left_out(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, status: QCStatus
):
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001", trace_ids=TRACE_IDS, n_traces=len(TRACE_IDS))
    write_points(
        dragged, status, [(10, 0, 3.0), (99, 1, 4.0), (40, 1, 4.0), (30, 2, 5.0)]
    )

    reader = get_reader(dragged)

    assert reader is not None
    caplog.clear()
    with caplog.at_level(logging.INFO):
        [_, (points, params, _)] = reader(dragged)
    assert stars(points, params) == [star(0, 3), star(2, 5)]
    # Each kept point is drawn in every slice.
    assert len(points) == 2 * len(Z_SLICES)
    left_out = (
        "rows have a trace ID that the image's trace_ids lacks, so they are left out"
    )
    csv = dragged / f"P0001.qc{status.value}.csv"
    assert warnings_in(caplog) == [f"2 of 4 {left_out}: {csv}"]


def test_without_trace_ids_each_point_is_placed_by_its_trace_index(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    """As for every run before looptrace v0.27.0, where the trace index may name another trace's slice."""
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001", n_traces=len(TRACE_IDS))
    write_points(dragged, QCStatus.PASS, [(10, 0, 3.0), (30, 1, 5.0)])
    write_points(dragged, QCStatus.FAIL, [(20, 0, 4.0)])

    reader = get_reader(dragged)

    assert reader is not None
    caplog.clear()
    with caplog.at_level(logging.INFO):
        _, (failures, fail_params, _), (passes, pass_params, _) = reader(dragged)
    assert stars(passes, pass_params) == [star(0, 3), star(1, 5)]
    assert stars(failures, fail_params) == [star(0, 4)]
    assert not warnings_in(caplog)
    # Said once for the folder, not once for each file
    [info] = [r for r in caplog.records if "trace_ids" in r.getMessage()]
    assert info.levelno == logging.INFO
    assert "looptrace before v0.27.0" in info.getMessage()


@pytest.mark.parametrize(
    "trace_ids",
    [[10, 20], [10, 10, 30], ["10", "20", "30"], [10, True, 30], 5, {"10": 0}],
    ids=["too-few", "repeated", "strings", "bool", "number", "object"],
)
def test_trace_ids_that_name_no_one_trace_for_each_slice_are_ignored(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, trace_ids: object
):
    dragged = tmp_path / "P0001"
    write_zarr(dragged, "P0001", trace_ids=trace_ids, n_traces=len(TRACE_IDS))
    write_points(dragged, QCStatus.PASS, [(10, 0, 3.0), (30, 1, 5.0)])

    reader = get_reader(dragged)

    assert reader is not None
    caplog.clear()
    with caplog.at_level(logging.INFO):
        [_, (passes, pass_params, _)] = reader(dragged)
    assert stars(passes, pass_params) == [star(0, 3), star(1, 5)]
    [warning] = warnings_in(caplog)
    assert "don't name one distinct trace ID for each of its" in warning
