{
  description = "ojuny-installer isos CI target";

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
              "heavy-flake-3-2"
              "heavy-offline-3-4"
              "offline-iso-size"
              "offline-unattended-iso-size"
            ]
          ) heavy;
        in
        pkgs.linkFarm "ojuny-installer-isos-full-${system}" (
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
