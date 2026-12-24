{
  lib,
  pkgs,
  inputs,
  modulesPath,
  settings,
  target,
  targetLatest,
  ...
}:

let
  targetPaths = [
    target.config.system.build.toplevel
    targetLatest.config.system.build.toplevel
    target.pkgs.stdenv
  ]
  ++ lib.optionals pkgs.stdenv.hostPlatform.isx86 [
    target.pkgs.microcode-intel
    target.pkgs.microcode-amd
  ]
  ++ [
    target.pkgs.base16-schemes
  ];
in
{
  imports = [
    (modulesPath + "/installer/cd-dvd/installation-cd-minimal.nix")
    (modulesPath + "/profiles/qemu-guest.nix")
    ./full-system.nix
    ./offline.nix
    ./live-media-eject.nix
    ./unattended-common.nix
  ];

  isoImage.edition = "unattended-offline";
  isoImage.volumeID = "OJUNY_UNATTENDED";
  image.baseName = lib.mkForce (
    "ojuny-unattended-offline"
    + lib.optionalString (
      pkgs.stdenv.hostPlatform.system != "x86_64-linux"
    ) "-${pkgs.stdenv.hostPlatform.system}"
  );
  isoImage.makeBiosBootable = pkgs.stdenv.hostPlatform.isx86;

  ojuny.gpu = lib.mkForce "generic";
  programs.dms-greeter.enable = lib.mkForce false;
  ojuny.plymouth.enable = lib.mkForce false;

  systemd.services.ojuny-unattended-install = {
    after = [ "network-online.target" ];
    wants = [ "network-online.target" ];
  };

  environment.etc."ojuny/target-toplevels".text = lib.concatMapStrings (
    path: path + "\n"
  ) targetPaths;

  isoImage.storeContents = lib.mkAfter (
    targetPaths
    ++ lib.optionals pkgs.stdenv.hostPlatform.isx86 [
      pkgs.grub2
      pkgs.grub2_efi
    ]
    ++ [
      pkgs.efibootmgr
      pkgs.fish
      pkgs.glibcLocales
    ]
  );
}
