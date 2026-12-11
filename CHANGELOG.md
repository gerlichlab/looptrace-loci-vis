# Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [v0.7.0] - 2026-12-11

### Added
* Read the QC pass/fail CSVs of looptrace v0.27.0, which renamed their columns: `trace_index`, `ref_timepoint_index`, `timepoint_index`, `z_box_px`, `y_box_px`, `x_box_px` and `fail_code`, where they were `traceIndex`, `regionIndex`, `timeIndex`, `z`, `y`, `x` and `failCode`. The plugin tells a file's naming by its header, and reads the CSVs of earlier releases as before. v0.6.0 took a CSV to have a header only if its first line held `timeIndex`, so it opened no folder of looptrace v0.27.0: napari gave it the folder, and it failed with "Parsing headerless CSV is no longer supported". See [looptrace issue 610](https://github.com/gerlichlab/looptrace/issues/610).

### Changed
* A folder whose CSV has neither naming's columns all in its header, such as a CSV without a header or an empty one, is declined, so napari moves on to other readers, and the reason is logged at debug level. The plugin accepted such a folder and failed once napari gave it the folder.
* looptrace v0.27.0 spells the locus spot visualization block the US way, `B19_LOCUS_SPOT_VISUALIZATION`. The plugin takes a block whose name ends in `_LOCUS_SPOT_VISUALIZATION` as it takes one ending in `_LOCUS_SPOT_VISUALISATION`: a folder there without CSVs of its own is refused with the places the CSVs were looked for, and a refusal of a QC filtering folder names the visualization block by both spellings.
* The bundled example is a folder to drag into napari, `looptrace_loci_vis/examples/P0001`: one made-up field of view as looptrace v0.27.0 publishes it, with its ZARR and both CSVs. The two CSVs it replaces had no header, so no release since v0.3.0 could read them. A test reads it.
* The user guide names the columns of both namings, and the block by both spellings.
* The user guide lists every QC fail code looptrace writes, with the config key that sets the limit of each check. It lacked `nxy` and `nz`, a fit too narrow in xy or z, which looptrace v0.26.2 added (#22).
* The layers are named `image`, `QC fail` and `QC pass`. Each took the name of the folder dropped, so that only a number napari added told them apart, such as `P0001 [1]` (#1).
* The tests check the points parsed, for each naming, with and without a QC fail CSV, where they checked only the kinds of the layers.

### Removed
* `HeadedTraceTimePointParser.REGION_INDEX_COLUMN` and `TIME_INDEX_COLUMN`: the parser for each naming names its columns in `COLUMNS`, a `PointsColumns`. `HeadedTraceTimePointParser` reads looptrace v0.27.0's, and `HeadedTraceTimePointParserBeforeV027` those of earlier releases.
* The Nix development shell on any system but macOS. On Linux it stops as it is evaluated, before it builds anything, with "the development shell and viewing with napari are supported on macOS only", and points to the new Platforms section of the README. The developers and all users view on macOS, and napari and PyQt6 are installed there only, so a shell elsewhere could not view. v0.5.0 had made the shell start on Ubuntu outside NixOS (#19), and its workaround goes too: the shell no longer provides zlib and the C++ standard library to the wheels Poetry installs, through `LD_LIBRARY_PATH`, which macOS doesn't read. CI still tests the reader, which needs no napari, on Linux, macOS and Windows.

### Fixed
* Each point is drawn in every z slice of the image, where it was drawn only down to the slice of the deepest point of its CSV: in a box of 12 slices whose deepest QC pass point was in slice 9, slices 10 and 11 showed no QC pass point at all (#10). `build_single_file_points_layer`, `records_to_qcpass_layer_data` and `records_to_qcfail_layer_data` take the deepest slice to draw, `z_max`.
* A point's star marks the z slice nearest the center of its fit, where it marked the slice below the center: a fit at z = 3.7 was starred in slice 3, though slice 3 spans z from 2.5 to 3.5, as looptrace fits on the voxels' indices. A center halfway between two slices goes to the upper one, as `floor(z + 0.5)` gives, not Python's `round`, which goes to the even one. A center beyond the image's deepest slice, as at z = 11.6 in an image of 12 slices, whose nearest slice would be 12, is starred in the deepest slice, 11, and the point is drawn in the image's slices only. `PointRecord.with_truncated_z` is renamed `with_nearest_z`. See [looptrace issue 602](https://github.com/gerlichlab/looptrace/issues/602).
* Each point is drawn on its own trace's images, by its row's trace ID, when the image's array names the trace of each slice along its first axis in its attribute `trace_ids`, as looptrace writes it from v0.27.0. Before, each point was drawn on the slice its row's trace index named, and looptrace before v0.27.0 counted the trace index in each CSV on its own, among the traces with a point in that CSV: wherever a trace had no point in a file, each later trace of that file was drawn on another trace's images, and a trace could have a different index in each file. See [looptrace issue 585](https://github.com/gerlichlab/looptrace/issues/585).
  * A row whose trace index isn't its trace ID's slice is drawn on that slice, and a row whose trace ID the image lacks is left out, each kind with one warning per file that counts the rows. `trace_ids` that don't name one distinct trace ID for each slice are ignored, with a warning.
  * Without `trace_ids`, as in every run before looptrace v0.27.0, each point is drawn on the slice its trace index names, as before, and an INFO message says that the points may be on another trace's images.
  * A CSV needs the trace ID column, `trace_id`, or `traceId` before looptrace v0.27.0, which looptrace writes in both namings, to be read.
  * `PointRecord.trace_id` holds the trace's ID in the run, where it held the trace index, and the new `PointRecord.trace_index` the trace's slice. `PointsColumns` names the trace ID's column too, and `build_single_file_points_layer` takes the slice of each trace, `slice_of_trace`. The example's array names its traces.

## [v0.6.0] - 2026-11-04

### Added
* Support for Python 3.14, alongside 3.12 and 3.13, as gertils v0.9.0 allows it. CI runs the tests, the formatting check and the linting on all three. The Nix shell stays on 3.12, and ruff targets it, as the lowest.
* Support for napari 0.10 on macOS: the plugin allows napari 0.5 to 0.10. In napari 0.10, a folder opens with its image and both points layers, on Python 3.12 and 3.14.

### Changed
* Depend on `gertils` v0.9.0, which no longer depends on numpydoc_decorator and allows Python 3.14.
* The lock is updated to the newest releases, among them napari 0.10.0, npe2 0.10.1, PyQt6 6.12 and pytest 9.2. The optional `dev` dependency group goes: nothing installed it, but its `pytest = "^7.2.0"` held the lock, and so the tests in CI, at pytest 7.4, from before Python 3.13 and 3.14.
* CI caches each job's environment on macOS and Windows too, where the cache held nothing: Poetry makes the environment in the checkout, as `.venv`, which is at the same path on every operating system. The cache is keyed by the full Python version, such as 3.12.11, instead of 3.12, since an environment points at the Python that made it, which the runner drops when its image moves to the next patch release.

### Removed
* The dependency on numpydoc_decorator, whose newest release allows only Python below 3.14. See [looptrace issue 584](https://github.com/gerlichlab/looptrace/issues/584). Each docstring its `@doc` wrote when a module was imported is now written in the source, so ruff's docstring rules check it and an editor shows it. A test checks what `@doc` checked as it wrote them: that each Parameters section names the parameters, or a dataclass's fields, in order, with their defaults. One summary that `@doc` wrapped over two lines takes one line. Where `@doc` expanded a type from an annotation into a long string, the docstring names the type alias from `_types.py` instead: `PathOrPaths` for `get_reader`'s path, `Reader or None` for what it returns, and `FlatPointRecord` for what `PointRecord.flatten` returns. `PointRecord.flatten` gets back the summary written in its source, "Create a simple list of components, as a row of layer data.", which `@doc` had replaced with "Flatten.", and keeps the Returns section `@doc` wrote. The type information for numpydoc_decorator in `typings/` goes too. With gertils v0.9.0, which drops it too, it leaves the lock.

## [v0.5.0] - 2026-11-02

### Added
* Support for Python 3.13, alongside 3.12. gertils v0.8.0 and the rest of the dependencies allow it, and CI runs the tests, the formatting check and the linting on both versions.
The lock takes `numpydoc_decorator` 2.3.0 on both, since 2.2.1 declares itself incompatible with 3.13. Nothing resolves differently between the two.
The Nix shell stays on 3.12, and ruff targets it, as the lower of the two.
* A folder with the ZARR and only one of the QC pass/fail CSVs opens, with the image and that one points layer, and a warning names the missing CSV. looptrace writes no CSV for a QC status that no spot of a field of view has, such as QC fail when every spot passed, and such a folder was refused with "Not exactly 3 files". A folder with a ZARR and neither CSV is still refused, as it has no points to show.

### Changed
* Depend on `gertils` v0.8.0, which requires zarr 3, and whose `read_zarr` reads zarr format 3 as well as format 2: the plugin opens a locus's images in either format.
See [looptrace issue 579](https://github.com/gerlichlab/looptrace/issues/579), which moves looptrace to zarr 3.
* The plugin no longer declares zarr, which it never imports: it reads its stores through gertils, and gertils v0.8.0 requires zarr 3.1 to 4. The declaration allowed zarr 2, with which neither gertils v0.8.0 nor the tests work. The tests, which write their stores with zarr 3, declare it in their dependency group.
* The usage docs describe the layout looptrace publishes since v0.24.0, where a folder of the locus spot visualisation block, named `P0001` or `P0001.TG_<group>`, holds its QC pass/fail CSVs beside the ZARR. The plugin looks for the CSVs in the QC filtering block, as runs before v0.24.0 need, only when the folder holds none of its own, and a refusal says both places they may be.
* A refusal for more or fewer than one QC filtering folder names the folders found.
* The Nix shell works on Ubuntu outside NixOS: it provides zlib and the C++ standard library to the wheels Poetry installs, and Node.js, on which pyright runs (#19).
* Type-check with `pyright` instead of `mypy`, as looptrace, gertils and spotfishing do. The package is checked strictly and the tests at the standard level.
* Format at ruff's default line length of 88, where it was 100, as in the other repositories behind looptrace.
* The reader logs through its module's logger, `looptrace_loci_vis.reader`, instead of the root logger, so that napari or an application can set the plugin's log level apart from its own.
* ruff 0.7.4 -> 0.17.3 and pyright 1.1.411 -> 1.1.414, the newest releases, as in looptrace, gertils and the other plugins. The configuration names the rules that ruff renamed (`TC002`, `TC003`), no longer names those it removed (`ANN101`, `ANN102`), and ignores two that every rule now brings in: a copyright notice in each file (`CPY001`), as the LICENSE covers them all, and `X | None` for `Optional[X]` (`UP045`), which ruff split out of `UP007`, already ignored. pyright 1.1.414 finds nothing new.

### Removed
* The module-level type variables of `looptrace_loci_vis.points_parser`, `Input`, `I1` and `I2`: its generic parser classes declare their own type parameters, as ruff asks for Python 3.12.
* Support for napari 0.4 on macOS: looptrace-loci-vis allows napari 0.5 to 0.9. napari 0.4.19.post1 requires numpy below 2, while the zarr and numcodecs this release is tested with need numpy 2. looptrace kept napari 0.4.19 by holding numpy below 1.25, which it can't with gertils v0.8.0, as that requires numpy 1.26. The reader passes only the names that napari has used for a point's outline since 0.5, `border_*`, where it chose between them and napari 0.4's `edge_*`.
* Support for Python 3.11. The floor is Python 3.12, which gertils v0.8.0 and the newest releases of numpy, zarr and numcodecs all need, and which looptrace already requires.

### Fixed
* A QC pass or fail CSV with only its header, as when every spot of a field of view passed QC or every one failed, no longer stops the folder from opening with `ValueError: max() iterable argument is empty`. The folder opens with an empty points layer for that file, and the warning names the file.
* A folder whose `.zarr` is a file is declined, so napari moves on to other readers, and a QC CSV that is a folder is left out, as a missing CSV is. The reader accepted a `.zarr` file and then failed to read it, and failed outright on a CSV folder, with `RuntimeError: Unexpected path!`.

## [v0.4.0] - 2026-10-13

### Changed
* Depend on `gertils` v0.7.0.
* Drop support for Python 3.10, which gertils v0.7.0 no longer supports: looptrace-loci-vis requires Python 3.11 or 3.12.
* Allow napari 0.5 to 0.9 on macOS, as well as 0.4.19.post1, where it was pinned at 0.4.19.post1 since napari 0.9 needs Python 3.11. The plugin's own lock and macOS CI use napari 0.9.2; looptrace, which holds numpy below the 1.25 that napari 0.9 needs, keeps 0.4.19.
* The Nix shell uses nixpkgs 26.05, with Poetry 2, and `poetry.lock` is in Poetry 2's format.
* CI installs the newest Poetry, as it already did: the `poetry-version` the workflows set, `1.7.1`, is not an input of the action that installs Poetry, so it had no effect. Each CI job caches its environment separately, per Python.

## [v0.3.7] - 2026-10-07

### Changed
* Open under napari 0.5 and later as well as 0.4. napari 0.5 renamed the Points layer's `edge_width`, `edge_width_is_relative` and `edge_color` arguments to `border_*`, and later releases refuse the old names, so a locus-spot folder failed to open with `add_points() got an unexpected keyword argument 'edge_width'` (seen on napari 0.9.2). The reader now passes whichever names the installed napari uses. The napari pin (`==0.4.19.post1` on macOS) is unchanged: napari 0.9 needs Python 3.11 or later, and this project still supports 3.10.

## [v0.3.6] - 2026-09-22

### Added
* Read the output published by `looptrace`'s Nextflow pipeline: when the dragged folder is in a `*_LOCUS_SPOT_VISUALISATION` block and holds only the ZARR, take the QC pass/fail CSVs from the same-named folder in the `*_LOCUS_SPOT_QC_FILTERING` block beside it.
* The search runs in that direction only, by design: the visualisation folder is the one to drop, and dropping the QC filtering folder is refused rather than resolved in reverse. The image is what the points are drawn on and what napari orders first, so one folder is the anchor; the mirror search would be the same code with the suffixes swapped, and is left out so there is a single story and a single set of failure modes. The refusal names the folder to drop instead.

### Changed
* Fix the usage docs, which said points files must have no header.
* A folder that cannot be read because it is the wrong half of the pair now says which folder to drop. Both halves previously refused with "Not exactly 3 files", which is true of either and says nothing about the choice; dropping the QC filtering folder is the likeliest mistake, since that is where somebody looking for QC results will click first. The refusal from a visualisation folder likewise says that the QC filtering block was searched for and what was found.

## [v0.3.5] - 2025-11-03

### Changed
* Depend on newest version (v0.6.1) of `gertils`, and adapt code accordingly.

## [v0.3.4] - 2025-04-01

### Changed
* Pin Napari at 0.4.19.post1
* Switch build to Poetry

## [v0.3.3] - 2025-03-28

### Changed
* Fix `ruff` at version 0.7.4, to try to avoid the metadata info version bump from 2.3 to 2.4.

## [v0.3.2] - 2025-03-26

### Changed
* Bump `ruff` back to v0.8.0, and pin the dependency there, since that's the [last `ruff` version before the updating metadata info version](https://github.com/astral-sh/ruff/issues/14681), which requires at least version 1.8.5 of Poetry.

## [v0.3.1] - 2025-03-21

### Changed
* Bump version of `gertils` dependency to v0.6.0.

## [v0.3.0] - 2025-02-15

### Added
* Support reading data from ROIs merged into tracing groups.

### Changed
* Relaxed the rules around the naming conventions/expectations for input data: namely, now the ZARR and CSV inputs need not have a name which corresponds exactly to the encoding of a one-based field of view count
* Removed support for parsing CSVs with no header.
* A new slider is now present, for regional barcode imaging timepoint (to support ROI merger into tracing groups).

## [v0.2.3] - 2024-11-27

### Changed
* Change example and test to match what will now come from `looptrace` v0.11

## [v0.2.2] - 2024-11-21

### Changed
* Update to newest version of `gertils` (v0.5.1).

## [v0.2.1] - 2024-11-21
This is compatible with the 0.11.x line of `looptrace`.

### Changed
* Support Python 3.12.
* Bump up dependencies on `gertils` and `numpydoc_decorator`.

## [v0.2.0] - 2024-05-30

### Changed
* This project now can use `pandas` and parses a table-like file (CSV) _with_ header, to support upstream changes in data generation by `looptrace`.
* Splitting old functionality out into separate modules

## [v0.1.0] - 2024-04-20
 
### Added
* This package, first release
