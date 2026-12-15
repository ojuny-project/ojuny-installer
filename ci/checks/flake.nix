{
  description = "ojuny-installer checks CI target";

  inputs.target.url = "path:../..";
  inputs.nixpkgs.follows = "target/nixpkgs";

  outputs =
    {
      self,
      target,
      nixpkgs,
    }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];

      mkFull =
        system:
        let
          pkgs = import nixpkgs { inherit system; };
          lib = pkgs.lib;
          light = lib.filterAttrs (
            name: _:
            !(builtins.elem name [
              "collect-install-report"
              "default"
              "install-report"
            ])
          ) target.checks.${system};
          checks =
            light
            // import (target.outPath + "/tests/light-nix/checks.nix") {
              inherit pkgs;
              self = target;
              inputs = target.inputs;
            };
        in
        pkgs.linkFarm "ojuny-installer-checks-full-${system}" (
          lib.mapAttrsToList (name: check: {
            inherit name;
            path = check;
          }) checks
        );
    in
    {
      hydraJobs = builtins.listToAttrs (
        map (system: {
          name = system;
          value = {
            full = mkFull system;
          };
        }) systems
      );
    };
}
