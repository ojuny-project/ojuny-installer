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
    inputs.nix-cache-discovery.nixosModules.default
  ];

  services.nix-cache-discovery = {
    enable = true;
    exclusive = true;
    port = 5055;
    discovery.auto = true;
    discovery.interval = 60;
    discovery.timeout = 2000;
    proxy.wait = 240;
    fallbackSubstituters = [
      "https://cache.nixos.org"
      "https://nix-cache.duxlabs.dev"
    ];
  };

  nix.settings = {
    connect-timeout = 30;
    download-attempts = 10;
    stalled-download-timeout = 600;
    trusted-substituters = [
      "https://cache.nixos.org"
      "https://nix-cache.duxlabs.dev"
    ];
    trusted-public-keys = [
      "cache.nixos.org-1:6NCHdD59X431o0gWypbMrAURkbJ16ZPMQFGspcDShjY="
      "dux-1:lrBykuzHKu9F6WsCbK83C9/uOrfqUY1kflRZtrUcMF0="
    ];
  };

  environment.etc."ojuny/discovery".text = "";

  documentation.enable = lib.mkForce false;
  documentation.man.enable = lib.mkForce false;
  documentation.doc.enable = lib.mkForce false;
  documentation.nixos.enable = lib.mkForce false;

  isoImage.edition = "unattended-discovery";
  isoImage.volumeID = "OJUNY_UNATTENDED_DISCOVERY";
  image.baseName = lib.mkForce (
    "ojuny-unattended-discovery"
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
