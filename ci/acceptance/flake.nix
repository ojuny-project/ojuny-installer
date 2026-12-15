{
  description = "ojuny-installer acceptance CI target";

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
          heavy = import (target.outPath + "/tests/heavy/checks.nix") {
            inherit pkgs;
            self = target;
            inputs = target.inputs;
          };
          checks = lib.filterAttrs (
            name: _:
            builtins.elem name [
              "heavy-tests-2-1"
              "heavy-tests-2-2"
              "heavy-tests-2-3"
              "heavy-tests-2-4"
            ]
          ) heavy;
        in
        pkgs.linkFarm "ojuny-installer-acceptance-full-${system}" (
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
