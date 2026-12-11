{
  # The latest stable release of nixpkgs. A tarball downloads much faster than a clone of the
  # whole repository; to update it, change the URL and get the new hash with
  # `nix-prefetch-url --unpack <url>`.
  pkgs ? import (builtins.fetchTarball {
    url = "https://github.com/NixOS/nixpkgs/archive/refs/tags/26.05.tar.gz";
    sha256 = "0am8xx09fx5yf2p0wb001v0jx1g5hrfb76h4r37xph378jgk7pcr";
  }) {},
  dev ? true,
}:
let py312 = pkgs.python312;
    poetryExtras = if dev then [ "formatting" "linting" "testsuite" ] else [ ];
    poetryInstallExtras = (
      if poetryExtras == [] then ""
      else pkgs.lib.concatStrings [ " --with " (pkgs.lib.concatStringsSep "," poetryExtras) ]
    );
in
# The developers and the users view on macOS, so napari is installed only there, and the
# shell refuses any other system before anything is built.
assert pkgs.stdenv.isDarwin || throw "looptrace-loci-vis: the development shell and viewing with napari are supported on macOS only. See README.md, Platforms.";
pkgs.mkShell {
  name = "looptrace-loci-vis-env";
  buildInputs = with pkgs; [ poetry ] ++ (if dev then [
    # for pyright to work on pure shell
    nodejs
  ] else []);
  shellHook = ''
    # To get this working on the lab machine, we need to modify Poetry's keyring interaction:
    # https://stackoverflow.com/questions/74438817/poetry-failed-to-unlock-the-collection
    # https://github.com/python-poetry/poetry/issues/1917
    export PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring

    poetry env use "${py312}/bin/python"
    installcmd="poetry sync -vvvv${poetryInstallExtras}"
    echo "Running installation command: $installcmd"
    eval "$installcmd"
    source "$(poetry env info --path)/bin/activate"
  '';
}

