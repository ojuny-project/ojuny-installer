{
  config,
  lib,
  pkgs,
  inputs,
  modulesPath,
  ...
}:

let
  extensions =
    (pkgs.callPackage ../packages/ojuny-calamares-extensions {
      templatePath = inputs.ojuny-template.outPath;
      prepareRepo =
        (inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system} or { }).prepare-repo or null;
      regenerateHardware =
        (inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system} or { }).regenerate-hardware
          or null;
      bootorder =
        (inputs.ojuny-template.packages.${pkgs.stdenv.hostPlatform.system} or { }).ojuny-bootorder or null;
      mkpasswd = pkgs.mkpasswd;
    }).overrideAttrs
      (previous: {
        postInstall = (previous.postInstall or "") + ''
          if [ -f $out/etc/calamares/modules/locale.conf ]; then
            substituteInPlace $out/etc/calamares/modules/locale.conf \
              --replace-fail "${pkgs.glibcLocales}" "${config.i18n.glibcLocales}"
          fi
        '';
      });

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

  environment.etc."ojuny/discovery".text = "";

  networking.networkmanager.wifi.powersave = false;

  # Live-only client patience for the installer. The cache daemon holds
  # requests while no peer is reachable, and these settings let the live nix
  # wait through a network drop instead of failing the install.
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

  documentation.enable = lib.mkForce false;
  documentation.man.enable = lib.mkForce false;
  documentation.doc.enable = lib.mkForce false;
  documentation.nixos.enable = lib.mkForce false;

  environment.defaultPackages = lib.mkForce [
    pkgs.gparted
    pkgs.nano
  ];

  desktop.ojuny.fileManager.enable = lib.mkForce false;

  programs.kdeconnect.enable = lib.mkForce false;
  qt.enable = lib.mkForce true;
  services.gvfs.enable = lib.mkForce false;
  services.udisks2.enable = lib.mkForce true;
  systemd.services.udisks2.wantedBy = [ "multi-user.target" ];
  services.dbus.packages = [ pkgs.kdePackages.kpmcore ];
  programs.git.package = pkgs.gitMinimal;

  desktop.ojuny.defaultApps = lib.mkForce [
    pkgs.ghostty
    inputs.ojuny-template.inputs.ojuny-desktop.inputs.dux-gop.packages.${pkgs.stdenv.hostPlatform.system}.default
    inputs.ojuny-template.inputs.ojuny-desktop.inputs.dux-search.packages.${pkgs.stdenv.hostPlatform.system}.default
    inputs.ojuny-template.inputs.ojuny-desktop.packages.${pkgs.stdenv.hostPlatform.system}.ojuny-WinMenu
  ];

  fonts.enableDefaultFonts = lib.mkForce false;
  fonts.packages = lib.mkForce [ pkgs.nerd-fonts.caskaydia-cove ];

  nixpkgs.overlays = [
    inputs.nom-cache-discovery.overlays.default
    (final: prev: {
      linux-firmware = prev.linux-firmware.overrideAttrs (old: {
        postInstall = (old.postInstall or "") + ''
          rm -rf $out/lib/firmware/{qcom,nvidia,mellanox,mrvl,mediatek,qed,netronome,dpaa2,ti-connectivity}
          find $out/lib/firmware -xtype l -delete
        '';
      });

      wlr-utils = final.runCommandLocal "wlr-utils" { } "mkdir -p $out/bin";

      kdePackages = prev.kdePackages.overrideScope (
        kfinal: kprev: {
          kdeconnect-kde = final.runCommandLocal "kdeconnect-kde" { } "mkdir -p $out/bin";
          kpmcore = kprev.kpmcore.overrideAttrs (old: {
            patches = (old.patches or [ ]) ++ [ ../packages/kpmcore-luks2-sector-size.patch ];
          });
        }
      );
    })
    (final: prev: {
      khal = prev.khal.overrideAttrs (old: {
        postInstall = (old.postInstall or "") + ''
          mkdir -p $man
        '';
      });

      tesseract = prev.tesseract.override {
        enableLanguages = [ "eng" ];
      };
    })
  ];

  time.timeZone = "UTC";
  system.nixos.distroName = "Ojuny";
  system.nixos.distroId = "ojuny";

  ojuny.gpu = lib.mkForce "generic";
  ojuny.plymouth.enable = lib.mkForce false;

  isoImage.edition = lib.mkForce "installer-discovery";
  isoImage.volumeID = lib.mkForce "OJUNY_DISCOVERY";
  isoImage.storeContents = lib.mkAfter config.ojuny.prebuildPaths;
  image.baseName = lib.mkForce (
    "ojuny-discovery"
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
  programs.partition-manager.enable = lib.mkForce false;
  i18n.supportedLocales = lib.mkForce [
    "en_US.UTF-8/UTF-8"
    "nl_NL.UTF-8/UTF-8"
  ];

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
    pkgs.btrfs-progs
    pkgs.cryptsetup
    pkgs.dosfstools
    pkgs.e2fsprogs
    pkgs.f2fs-tools
    pkgs.gptfdisk
    pkgs.kdePackages.kpmcore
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
