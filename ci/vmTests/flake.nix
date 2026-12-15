{
  description = "ojuny-installer vmTests CI target";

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
          patches = import (target.outPath + "/tests/heavy/patches.nix") {
            inherit pkgs;
            self = target;
            inputs = target.inputs;
          };
          checks =
            lib.filterAttrs (
              name: _:
              builtins.elem name [
                "heavy-iso-8-3"
                "heavy-tests-3-5"
              ]
            ) heavy
            // patches;
        in
        pkgs.linkFarm "ojuny-installer-vmTests-full-${system}" (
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
