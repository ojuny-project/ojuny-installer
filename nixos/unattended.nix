{
  config,
  lib,
  pkgs,
  inputs,
  modulesPath,
  settings,
  ...
}:

{
  imports = [
    (modulesPath + "/installer/cd-dvd/installation-cd-minimal.nix")
    (modulesPath + "/profiles/qemu-guest.nix")
    ./live-media-eject.nix
    ./unattended-common.nix
    ./preload.nix
  ];

  isoImage.edition = "unattended";
  image.baseName = lib.mkForce (
    "ojuny-unattended"
    + lib.optionalString (
      pkgs.stdenv.hostPlatform.system != "x86_64-linux"
    ) "-${pkgs.stdenv.hostPlatform.system}"
  );
  isoImage.makeBiosBootable = pkgs.stdenv.hostPlatform.isx86;
  isoImage.storeContents = lib.mkAfter config.ojuny.prebuildPaths;

  systemd.services.ojuny-unattended-install = {
    after = [ "network-online.target" ];
    wants = [ "network-online.target" ];
  };
}
