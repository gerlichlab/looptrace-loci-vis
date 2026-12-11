## Examples
`P0001/` is one field of view's folder as looptrace v0.27.0 publishes it in `B19_LOCUS_SPOT_VISUALIZATION`: drag it into napari to see what the plugin shows.
It holds the image, `P0001.zarr`, in zarr format 3, whose array names the trace of each slice along its first axis in its attribute `trace_ids`, and the points, `P0001.qcpass.csv` and `P0001.qcfail.csv`, with the header looptrace v0.27.0 writes.

The data are made up: 2 traces, with the IDs 4 and 9, of 4 timepoints, each a box of 12 × 24 × 24 voxels with one Gaussian spot on a flat background, at the center the CSVs give.
4 spots pass QC, and 4 fail it, each drawn to match its fail codes: a dim one fails `S`, one away from where the trace's other spots are fails `R`, a wide one fails `xy z`, and one a single voxel wide fails `nxy`.
