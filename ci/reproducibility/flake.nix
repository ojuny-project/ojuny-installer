{
  description = "ojuny-installer reproducibility CI target";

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
          checks = import (target.outPath + "/tests/heavy/reproducibility.nix") {
            inherit pkgs;
            self = target;
            inputs = target.inputs;
          };
        in
        pkgs.linkFarm "ojuny-installer-reproducibility-full-${system}" (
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
