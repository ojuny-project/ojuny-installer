{
  description = "ojuny-installer installReport CI target";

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
          checks = lib.filterAttrs (
            name: _:
            builtins.elem name [
              "collect-install-report"
              "install-report"
            ]
          ) target.checks.${system};
        in
        pkgs.linkFarm "ojuny-installer-installReport-full-${system}" (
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
