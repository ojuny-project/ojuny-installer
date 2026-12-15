{
  pkgs,
  self,
  inputs,
}:
let
  lib = pkgs.lib;
  system = pkgs.stdenv.hostPlatform.system;
  source = lib.cleanSource ../..;
in
{
  # INVENTORY: tests.4.3
  heavy-tests-4-3 =
    pkgs.runCommand "heavy-tests-4-3-reproducibility"
      {
        nativeBuildInputs = [
          pkgs.coreutils
          pkgs.git
          pkgs.jq
          pkgs.nix
        ];
        requiredSystemFeatures = [ "big-parallel" ];
      }
      ''
        export HOME=$TMPDIR
        export NIX_CONFIG="experimental-features = nix-command flakes"

        cp -r ${source} source
        chmod -R u+w source

        for store in store-one store-two; do
          nix build \
            --store "$PWD/$store" \
            "path:$PWD/source#packages.${system}.ojuny-iso" \
            --no-link \
            --print-out-paths > "$store.out"
          iso="$(echo "$(cat "$store.out")"/iso/*.iso)"
          test -f "$iso"
          nix hash path "$iso" > "$store.path-hash"
          sha256sum "$iso" | cut -d' ' -f1 > "$store.file-hash"
        done

        cmp store-one.path-hash store-two.path-hash
        cmp store-one.file-hash store-two.file-hash
        touch $out
      '';
}
