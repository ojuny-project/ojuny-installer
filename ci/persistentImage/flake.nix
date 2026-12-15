{
  description = "ojuny-installer persistentImage CI target";

  inputs.target.url = "path:../..";
  inputs.nixpkgs.follows = "target/nixpkgs";

  outputs =
    {
      self,
      target,
      nixpkgs,
    }:
    let
      systems = [ "x86_64-linux" ];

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
          persistent = import (target.outPath + "/tests/heavy/persistent.nix") {
            inherit pkgs;
            self = target;
            inputs = target.inputs;
          };
          checks = lib.filterAttrs (name: _: name == "heavy-persistent-2-5") heavy // persistent;
        in
        pkgs.linkFarm "ojuny-installer-persistentImage-full-${system}" (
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
