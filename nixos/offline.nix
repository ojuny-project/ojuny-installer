{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:

let
  template = inputs.ojuny-template;
  lock = builtins.fromJSON (builtins.readFile (template.outPath + "/flake.lock"));

  lockedInputs = builtins.filter (node: node ? locked && node.locked ? narHash) (
    builtins.attrValues lock.nodes
  );

  # Non-flake inputs are plain source trees. Point them at the full repository
  # so they can be rewritten to path locks without a dir.
  nonFlakeInputPaths = lib.mapAttrs (_: node: toString (fetchLocked node.locked)) (
    lib.filterAttrs (
      _: node: node ? locked && node.locked ? narHash && !(node.flake or true)
    ) lock.nodes
  );

  # Keep the whole repository for a dir input. The subflake can import files
  # above its own directory, so copying only the dir breaks relative paths.
  fetchLocked =
    locked:
    if locked ? dir then
      builtins.fetchTree (
        removeAttrs locked [
          "dir"
          "narHash"
        ]
      )
    else
      builtins.fetchTree locked;

  flakeInputs = [ template.outPath ] ++ map (node: fetchLocked node.locked) lockedInputs;
in
{
  imports = [ ./preload.nix ];

  nix.settings.substituters = lib.mkForce [ ];
  nix.settings.extra-substituters = lib.mkForce [ ];
  nix.settings.trusted-substituters = lib.mkForce [ ];
  nix.settings.flake-registry = lib.mkForce "";

  environment.etc."ojuny/offline".text = "";

  environment.etc."ojuny/flake-inputs".text = lib.concatMapStrings (path: path + "\n") flakeInputs;

  environment.etc."ojuny/flake-input-paths".text = builtins.toJSON nonFlakeInputPaths;

  isoImage.storeContents = lib.mkAfter (flakeInputs ++ config.ojuny.preloadPaths);

  isoImage.compressImage = false;
  isoImage.squashfsCompression =
    if pkgs.stdenv.hostPlatform.isx86 then "xz -Xbcj x86 -Xdict-size 100%" else "xz -Xdict-size 100%";
}
