{
  lib,
  pkgs,
  inputs,
  modulesPath,
  target,
  targetLatest,
  ...
}:

let
  extensions = pkgs.callPackage ../packages/ojuny-calamares-extensions {
    templatePath = inputs.ojuny-template.outPath;
    prepareRepo =
      (inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system} or { }).prepare-repo or null;
    regenerateHardware =
      (inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system} or { }).regenerate-hardware
        or null;
    bootorder =
      (inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system} or { }).ojuny-bootorder or null;
    mkpasswd = pkgs.mkpasswd;
    offline = true;
  };

  calamaresPkg = pkgs.calamares.overrideAttrs (previous: {
    patches =
      lib.filter (patch: !(lib.hasInfix "dont-allow-manual-luks" (toString patch))) (
        previous.patches or [ ]
      )
      ++ [
        ../packages/calamares-compact-locale.patch
        ../packages/calamares-partition-note.patch
        ../packages/calamares-ojuny-esp.patch
        ../packages/calamares-ojuny-home.patch
        ../packages/calamares-ojuny-summary.patch
        ../packages/calamares-ojuny-summary-window.patch
        ../packages/calamares-status-message.patch
      ];
  });

  calamares = pkgs.callPackage ../packages/calamares-ojuny.nix {
    calamares = calamaresPkg;
    inherit extensions;
  };

  templateRevision = inputs.ojuny-template.rev or inputs.ojuny-template.dirtyRev or "unknown";

  targetPaths = [
    target.config.system.build.toplevel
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
    (modulesPath + "/installer/cd-dvd/installation-cd-graphical-base.nix")
    ./full-system.nix
    ./offline.nix
    ./live-media-eject.nix
    ./debug.nix
  ];

  nixpkgs.overlays = [
    inputs.nom-cache-discovery.overlays.default
    (final: prev: {
      khal = prev.khal.overrideAttrs (old: {
        postInstall = (old.postInstall or "") + ''
          mkdir -p $man
        '';
      });

      tesseract = prev.tesseract.override {
        enableLanguages = [ "eng" ];
      };

      kdePackages = prev.kdePackages.overrideScope (
        kfinal: kprev: {
          kpmcore = kprev.kpmcore.overrideAttrs (old: {
            patches = (old.patches or [ ]) ++ [ ../packages/kpmcore-luks2-sector-size.patch ];
          });
        }
      );
    })
  ];

  system.nixos.distroName = "Ojuny";
  system.nixos.distroId = "ojuny";

  ojuny.gpu = lib.mkForce "generic";

  isoImage.edition = lib.mkForce "installer-offline";
  isoImage.volumeID = "OJUNY_OFFLINE";
  image.baseName = lib.mkForce (
    "ojuny-offline"
    + lib.optionalString (
      pkgs.stdenv.hostPlatform.system != "x86_64-linux"
    ) "-${pkgs.stdenv.hostPlatform.system}"
  );

  desktop.ojuny.mango.execOnce = lib.mkForce [
    "dms run"
    "wl-clip-persist --clipboard both"
    "wl-paste --type text --watch cliphist store"
    "wl-paste --type image --watch cliphist store"
    "ydotoold"
    "${pkgs.dbus}/bin/dbus-update-activation-environment --systemd DISPLAY WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE NIXOS_OZONE_WL XCURSOR_THEME XCURSOR_SIZE"
    "systemctl --user reset-failed"
    "systemctl --user start mango-session.target"
    "systemctl --user start ojuny-install.service"
  ];

  desktop.ojuny.mango.exec = lib.mkForce [
    "${pkgs.bash}/bin/sh -c 'if mmsg get all-layers 2>/dev/null | grep -q dms; then (${pkgs.coreutils}/bin/sleep 5; systemctl --user stop ojuny-login-splash.service) >/dev/null 2>&1 & fi'"
  ];

  desktop.ojuny.mango.rules.window_rule = [
    {
      app_id = "calamares";
      is_floating = 1;
    }
    {
      title = "Ojuny Installer";
      is_floating = 1;
      width = 0.8;
      height = 0.8;
    }
  ];

  desktop.ojuny.mango.binds.common = {
    focusDown = {
      modifier = [
        "CTRL"
        "ALT"
      ];
      keys = [ "delete" ];
      dispatcher = "spawn_shell";
      args = "ghostty";
      description = "ctrl+alt+delete ghostty bind";
      group = "debug";
    };
  };

  services.displayManager.defaultSession = "ojuny";
  services.displayManager.autoLogin = {
    enable = true;
    user = "nixos";
  };

  services.speechd.enable = lib.mkForce false;

  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];

  security.polkit.enablePkexecWrapper = true;
  programs.partition-manager.enable = true;
  i18n.supportedLocales = [ "all" ];

  environment.etc."ojuny/template-revision".text = templateRevision;

  environment.systemPackages = [
    calamares
    pkgs.nix-output-monitor
    (pkgs.makeDesktopItem {
      name = "ojuny-install";
      desktopName = "Install Ojuny";
      exec = "${calamares}/bin/ojuny-install";
      icon = "system-software-install";
      categories = [ "System" ];
      terminal = false;
    })
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.nix-settings-gui
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.ojuny-welcome
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.nix-regedit
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.nix-shell-gui
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.simple-nix-update-gui
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.simple-nix-update-gui-daemon
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.ojuny-cli
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.ojuny-patches-cli
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.mango
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.dux
    inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system}.dms-greeter
    pkgs.btrfs-progs
    pkgs.cryptsetup
    pkgs.dosfstools
    pkgs.e2fsprogs
    pkgs.f2fs-tools
    pkgs.glibcLocales
    pkgs.gptfdisk
    pkgs.mkpasswd
    pkgs.nixos-facter
    pkgs.parted
    pkgs.util-linux
    pkgs.xfsprogs
    pkgs.zsh
  ];

  services.upower.enable = true;

  systemd.user.services.ojuny-install = {
    description = "Ojuny Calamares installer";
    wantedBy = [ ];
    after = [ "graphical-session.target" ];
    environment.QT_QPA_PLATFORM = "wayland;xcb";
    serviceConfig = {
      ExecStart = "${calamares}/bin/ojuny-install";
      Restart = "on-failure";
      RestartSec = 2;
    };
  };

  ojuny.plymouth.enable = lib.mkForce false;

  environment.etc."ojuny/target-toplevels".text = lib.concatMapStrings (
    path: path + "\n"
  ) targetPaths;

  isoImage.storeContents = lib.mkAfter targetPaths;
}
