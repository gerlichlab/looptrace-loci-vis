## Viewing locus spots
First, check the general information about [installation and environment](./README.md#installation-and-environment).

### Quickstart
To visualise the locus spots, you need to __drag-and-drop a _folder___ into an active Napari window.

To try the plugin without a `looptrace` run, drag the [example folder](../looptrace_loci_vis/examples/), `looptrace_loci_vis/examples/P0001`.

#### From a `looptrace` run
Drag __one field of view's folder__ from the locus spot visualization block:
```text
Analysis_NNN_<timestamp>/B19_LOCUS_SPOT_VISUALIZATION/P0001/
```
looptrace spells the block `B19_LOCUS_SPOT_VISUALIZATION` since v0.27.0, and `B19_LOCUS_SPOT_VISUALISATION` before; the plugin reads both.
Since looptrace v0.24.0, folders are named after the field of view, `P0001`, or `P0001.TG_<group>` for each trace group, and each holds the image and its QC pass/fail CSVs:
```text
Analysis_NNN_<timestamp>/B19_LOCUS_SPOT_VISUALIZATION/P0001/P0001.zarr
                                                           P0001.qcpass.csv
                                                           P0001.qcfail.csv
```
looptrace writes no CSV for a QC status that no spot has: a field of view whose spots all passed QC has no `.qcfail.csv`. The folder opens with the layers for the CSVs it has, and a warning names each CSV that's missing.

Before v0.24.0, folders were named `<fov>__<region name>`, or just `<fov>__` (e.g., `P0001__`) when the region had no name, and held only the image. The QC pass/fail CSVs were published by a different block, so when the folder holds no CSV of its own, the plugin reads them from the folder of the same name in the QC filtering block of the same analysis folder:
```text
Analysis_NNN_<timestamp>/
├── B17_LOCUS_SPOT_QC_FILTERING/P0001__Chr2a/P0001__Chr2a.qcpass.csv
│                                            P0001__Chr2a.qcfail.csv
└── B19_LOCUS_SPOT_VISUALISATION/P0001__Chr2a/P0001__Chr2a.zarr
```
The blocks are matched by the end of their names (`_LOCUS_SPOT_VISUALISATION` or `_LOCUS_SPOT_VISUALIZATION`, and `_LOCUS_SPOT_QC_FILTERING`), not by their numbers. If you copy such data elsewhere, keep both block folders side by side.

Dragging the QC filtering block's folder, or a whole block folder, loads no layers.

#### From any other folder
A folder can instead hold the items itself:
* ZARR (folder) array with name matching the folder it's in (up to the `.zarr` extension)
* `*.qcfail.csv`: CSV file with coordinate of spot fit centers, and column encoding QC fail reasons
* `*.qcpass.csv`: same as QC fail file, but without column for failures

The CSVs need a header, with [the columns of one of looptrace's namings](#the-columns-of-the-qc-passfail-csvs).

The prefixes of these filenames must match the name of the folder they're in.
Either CSV may be missing, but not both: a folder holding only a ZARR is refused, as it has no points to show.

For the image layer, you'll want to select "continuous" rather than "once" for the "auto-contrast" setting in the upper-left area of the Napari window. 
For each new unit/collection of data to view, you'll need to clear the layers from the active Napari window, then drag in the next folder.

### What you should see / notice
* __Sliders__: A Napari window with four sliders (trace on bottom, regional barcode index above that, timepoint index in above that, $z$ slice on top) should be displayed. The trace slider counts the image's traces from 0; see [which trace a point is drawn on](#which-trace-a-point-is-drawn-on).
* __Colors__: Yellow indicates a locus spot that passed all QC filters, and blue indicates that the spot failed at least one QC filter. 
* __Sizes and Shapes__: A larger star indicates that you're viewing the $z$-slice nearest the center of the Gaussian fit to the locus spot pixels, the slice that holds it: slice $i$ spans $z$ from $i - 0.5$ to $i + 0.5$, so a center at $z = 3.7$ is starred in slice 4. A smaller point/circle is shown when you're in a non-central $z$-slice: each point is drawn in every $z$-slice of the image. Text is shown for QC-fail points
* __Text__: Text labels encode [QC failure reasons](#qc-failure-codes).

### Which trace a point is drawn on
The image holds one trace on each slice along its first axis, the trace slider. From looptrace v0.27.0, the image's array names the trace of each slice, in its attribute `trace_ids`, and the plugin draws each point on the slice of its row's trace ID (`trace_id`, before v0.27.0 `traceId`).
* A row whose trace index (`trace_index`) names another slice is drawn on its trace ID's slice all the same, and a warning says how many rows of the file did so.
* A row whose trace ID isn't among the image's `trace_ids` is left out, and a warning says how many rows of the file were.
* If `trace_ids` doesn't name one distinct trace ID for each slice, the plugin warns and ignores it.

Without `trace_ids`, as in every run of looptrace before v0.27.0, each point is drawn on the slice its row's trace index names, and the plugin says so in an INFO message. Those runs counted the trace index in each CSV on its own, among the traces that have a point in that CSV, so a trace with no point in a file moves every later trace of that file onto the slice before its own: the points may be drawn on another trace's images ([looptrace issue 585](https://github.com/gerlichlab/looptrace/issues/585)).

### QC failure codes
A QC-fail point's text lists the codes of the QC checks its spot fails, separated by spaces, such as `R S`. Each check's limit is a key of looptrace's parameters config, named here as since looptrace v0.27.0, and in brackets as before.
* `R`: "far from its *R*egion" -- the spot's center is more than `max_distance_to_region_center_nm` (`max_dist`) from the center of its regional spot, or, from looptrace v0.27.0, the fit at its regional timepoint failed, so that the region has no center.
* `S`: "too little *S*ignal" -- the fit's amplitude is no more than `min_locus_amplitude_to_background` (`A_to_BG`) times its background.
* `xy`: the fit's too diffuse in `xy`: its standard deviation in `xy` is no less than `locus_sigma_xy_max_nm` (`locus_sigma_xy_max`).
* `z`: the fit's too diffuse in `z`: its standard deviation in `z` is no less than `locus_sigma_z_max_nm` (`locus_sigma_z_max`).
* `nxy`: the fit's too narrow in `xy`: its standard deviation in `xy` is less than `locus_sigma_xy_min_nm` (`locus_sigma_xy_min`). Most likely it has narrowed onto a single bright voxel of noise. From looptrace v0.26.2, and only when the config sets the minimum.
* `nz`: the fit's too narrow in `z`: its standard deviation in `z` is less than `locus_sigma_z_min_nm` (`locus_sigma_z_min`). From looptrace v0.26.2, and only when the config sets the minimum.
* `O`: "*O*ut of bounds" -- on at least one axis, the fit's center is no more than `locus_bounds_margin_sigmas` of its standard deviations (`1` when unset) inside its box.

From v0.27.0, looptrace's tables have one more code, `f`, for a spot whose fit failed. It never shows here: a failed fit has no center to draw, so looptrace leaves it out of the QC fail CSV.

### Details and troubleshooting
* Each image file should have a `.zarr` extension.
* Each points file should have a `.qc(pass|fail).csv` extension.
* Each `.zarr` should either be an array itself, or have a single `0` subfolder that is one. An array in zarr format 3 has a `zarr.json` immediately inside it, and one in zarr format 2 a `.zarray`; the plugin reads both formats.
* Each points file should have a header, with [the columns of one of looptrace's namings](#the-columns-of-the-qc-passfail-csvs). If no naming has all its columns in a CSV's header, the plugin declines the folder, as it declines any folder that isn't a locus spot folder: napari doesn't open it with this plugin, and may offer it to another reader. The reason is logged at debug level, by the logger `looptrace_loci_vis.reader`.
* Ensure that "continuous" rather than "once" is selected for the "auto-contrast" setting in the upper-left area of the Napari window.

### The columns of the QC pass/fail CSVs
looptrace renamed the columns of the CSVs in v0.27.0. The plugin reads either naming, and tells which a file has by its header:

| The column holds | looptrace v0.27.0 and later | looptrace before v0.27.0 |
| --- | --- | --- |
| the trace's ID in the run | `trace_id` | `traceId` |
| the trace's slice along the image's first axis (before looptrace v0.27.0, counted from 0 within the file) | `trace_index` | `traceIndex` |
| the regional timepoint, counted from 0 within the trace group | `ref_timepoint_index` | `regionIndex` |
| the timepoint, counted from 0 among the region's timepoints (among all timepoints without a locus grouping) | `timepoint_index` | `timeIndex` |
| the center of the spot's fit in its box, in pixels | `z_box_px`, `y_box_px`, `x_box_px` | `z`, `y`, `x` |
| the codes of the QC checks the spot fails, in the QC fail file only | `fail_code` | `failCode` |

The plugin reads only these. looptrace writes two more, which the plugin leaves out: the regional timepoint and the timepoint as the run numbers them, `ref_timepoint` and `timepoint` since v0.27.0, and `regionTime` and `locusTime` before.

### Frequently asked questions (FAQ)
1. __Why blue and yellow as the colors for QC-fail and QC-pass (respectively) spots?__\
    This pair of colors is relatively tends to be seen roughly the same (or at least to maintain sharp contrast) by a colorblind person as for a non-colorblind person.
1. __Which layer is which?__\
    `image` holds the locus spots' images, `QC fail` the points of the spots that failed QC, and `QC pass` those of the spots that passed. A folder without a QC fail or QC pass CSV has no layer of that name. If you drag in another folder without clearing the layers, napari tells its layers apart from the first folder's by a number in brackets, such as `QC pass [1]`.
1. __Why are some points a different shape or size?__\
    A star represents the center of the locus point's Gaussian fit when viewing the $z$-slice nearest that center, the slice that holds it; a center halfway between two slices is starred in the upper one. A center beyond the image's deepest slice, as near the edge of a spot's box, is starred in that deepest slice. In all other slices/planes, a circle/dot is used instead of a star.
1. __Why is a point drawn on another trace's images?__\
    In a run of looptrace before v0.27.0, the image doesn't name its traces, and the points are placed by the trace index each CSV counted on its own: see [which trace a point is drawn on](#which-trace-a-point-is-drawn-on). From v0.27.0, each point is drawn on its trace's slice.
1. __Why are some slices entirely empty?__\
    This can happen when the bounding box for the region went outside actual image boundaries, resulting in a case of unextractable data.
1. __Why do some slices lack a point at all?__\
    A point is drawn in every $z$-slice of the image, so a trace's timepoint lacks one in all its slices or in none. looptrace writes no point for a spot whose fit failed, or whose fit's center lies outside the spot's box ($z$-stack / rectangular prism), as there is nowhere in the box to draw it.
