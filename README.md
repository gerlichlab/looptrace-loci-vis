# looptrace-loci-vis
Visualisation (in `napari`) of locus-specific spots from looptrace

## Platforms
Viewing with napari, and the Nix development shell, are supported on macOS only, where the developers and the users work.
* On Linux and Windows, `nix-shell` stops at once with "the development shell and viewing with napari are supported on macOS only", before it builds anything.
* napari and PyQt6 are installed on macOS only: `pyproject.toml` marks them `sys_platform == 'darwin'`. Elsewhere, the plugin installs without them, and can't show anything.
* CI still tests the reader, which needs no napari, on Linux, macOS and Windows.

To view looptrace's outputs, use looptrace's own Nix shell on macOS: it installs napari with all three of looptrace's plugins, this one among them, and napari-ome-zarr.
