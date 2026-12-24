{
  config,
  lib,
  pkgs,
  inputs,
  modulesPath,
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
in
{
  imports = [
    (modulesPath + "/installer/cd-dvd/installation-cd-graphical-base.nix")
    ./live-media-eject.nix
    ./debug.nix
    ./preload.nix

    inputs.ojuny-template.modules.nixos.system-graphics
    inputs.ojuny-template.modules.nixos.system-facter
    inputs.ojuny-template.modules.nixos.system-hardware-profile
    inputs.ojuny-template.modules.nixos.system-accessibility
    inputs.ojuny-template.modules.nixos.system-plymouth
    inputs.ojuny-template.inputs.nix-settings-gui.nixosModules.default
    inputs.ojuny-template.modules.nixos.applications-browser
    inputs.ojuny-template.modules.nixos.desktop-mango
    inputs.ojuny-template.modules.nixos.desktop-mangosettings
    inputs.ojuny-template.modules.nixos.desktop-mangomaster
    inputs.ojuny-template.modules.nixos.desktop-mangodwindle
    inputs.ojuny-template.modules.nixos.desktop-mangoworkspaces
    inputs.ojuny-template.modules.nixos.desktop-scroller
    inputs.ojuny-template.modules.nixos.desktop-display
    inputs.ojuny-template.modules.nixos.desktop-style-theme
    inputs.ojuny-template.modules.nixos.desktop-style-typography
    inputs.ojuny-template.modules.nixos.desktop-style-compositor
    inputs.ojuny-template.modules.nixos.desktop-style-shell
    inputs.ojuny-template.modules.nixos.desktop-bar
    inputs.ojuny-template.modules.nixos.desktop-dock
    inputs.ojuny-template.modules.nixos.desktop-dashboard
    inputs.ojuny-template.modules.nixos.desktop-notifications
    inputs.ojuny-template.modules.nixos.desktop-clipboard
    inputs.ojuny-template.modules.nixos.desktop-menu
    inputs.ojuny-template.modules.nixos.desktop-plugins
    inputs.ojuny-template.modules.nixos.desktop-binds
    inputs.ojuny-template.modules.nixos.desktop-autostart
    inputs.ojuny-template.modules.nixos.desktop-input
    inputs.ojuny-template.modules.nixos.desktop-login
    inputs.ojuny-template.modules.nixos.desktop-controlcenter
    inputs.ojuny-template.modules.nixos.desktop-gestures
    inputs.ojuny-template.modules.nixos.desktop-launcher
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

  environment.etc."ojuny/template-revision".text = templateRevision;

  ojuny.gpu = lib.mkForce "generic";
  ojuny.plymouth.enable = lib.mkForce false;

  isoImage.edition = lib.mkForce "installer";
  isoImage.volumeID = lib.mkForce "OJUNY_INSTALLER";
  image.baseName = lib.mkForce (
    "ojuny-installer"
    + lib.optionalString (
      pkgs.stdenv.hostPlatform.system != "x86_64-linux"
    ) "-${pkgs.stdenv.hostPlatform.system}"
  );
  isoImage.storeContents = lib.mkAfter config.ojuny.prebuildPaths;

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
  time.timeZone = "UTC";
  i18n.supportedLocales = [ "all" ];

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
}
