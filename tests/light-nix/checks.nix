{
  pkgs,
  self,
  inputs,
}:
let
  lib = pkgs.lib;
  system = pkgs.stdenv.hostPlatform.system;
  nameSuffix = lib.optionalString (system != "x86_64-linux") "-${system}";

  cfg =
    name:
    let
      suffixed = "${name}-aarch64";
    in
    if system != "x86_64-linux" && builtins.hasAttr suffixed self.nixosConfigurations then
      self.nixosConfigurations.${suffixed}.config
    else
      self.nixosConfigurations.${name}.config;
  pkg = name: self.packages.${system}.${name};

  lock = builtins.fromJSON (builtins.readFile ../../flake.lock);
  rootInputs = lock.nodes.root.inputs;

  source = lib.cleanSource ../..;
  text = path: builtins.readFile (source + "/" + path);
  has = path: needle: lib.hasInfix needle (text path);

  names =
    values:
    map (
      value: if builtins.isAttrs value then (value.name or "") else builtins.baseNameOf (toString value)
    ) values;
  anyName = needle: values: lib.any (name: lib.hasInfix needle name) (names values);
  allNames = needles: values: lib.all (needle: anyName needle values) needles;

  settingsJson = name: builtins.fromJSON (cfg name).environment.etc."ojuny/settings.json".text;
  nonEmptyLines = value: lib.filter (line: line != "") (lib.splitString "\n" value);

  test =
    name: script:
    pkgs.runCommand "light-nix-${name}" {
      nativeBuildInputs = [
        pkgs.bash
        pkgs.coreutils
        pkgs.gnugrep
        pkgs.jq
      ];
    } script;
  pass = name: test name "touch $out";
in
{
  # INVENTORY: flake.1.1
  light-nix-flake-1-1 =
    assert
      builtins.attrNames (builtins.removeAttrs inputs [ "self" ]) == [
        "disko"
        "flake-parts"
        "impermanence"
        "nix-cache-discovery"
        "nixpkgs"
        "nom-cache-discovery"
        "ojuny-template"
        "settings"
      ];
    pass "flake-1-1";

  # INVENTORY: flake.1.2
  light-nix-flake-1-2 =
    assert
      rootInputs.nixpkgs == [
        "ojuny-template"
        "nixpkgs"
      ];
    assert
      rootInputs.nom-cache-discovery == [
        "ojuny-template"
        "nom-cache-discovery"
      ];
    assert lock.nodes.disko.inputs.nixpkgs == [ "nixpkgs" ];
    assert lock.nodes.impermanence.inputs.nixpkgs == [ "nixpkgs" ];
    assert lock.nodes."nix-cache-discovery".inputs.nixpkgs == [ "nixpkgs" ];
    pass "flake-1-2";

  # INVENTORY: flake.1.3
  light-nix-flake-1-3 =
    assert lock.nodes.settings.locked.type == "path";
    assert lock.nodes.settings.locked.path == "./unattended/default";
    assert
      builtins.filter (name: (lock.nodes.${name}.locked.type or null) == "path") (
        builtins.attrNames lock.nodes
      ) == [ "settings" ];
    pass "flake-1-3";

  # INVENTORY: flake.1.4
  light-nix-flake-1-4 =
    assert has "flake.nix" ''settings.url = "path:./unattended/default"'';
    assert has "flake.nix" "(inputs.settings.settings or { })";
    pass "flake-1-4";

  # INVENTORY: flake.1.5
  light-nix-flake-1-5 =
    assert has "flake.nix" "(inputs.settings.settings or { })";
    pass "flake-1-5";

  # INVENTORY: flake.1.6
  light-nix-flake-1-6 =
    assert has "scripts/make-unattended-iso.sh" "--no-write-lock-file";
    assert has "scripts/make-unattended-iso.sh" "--override-input settings";
    pass "flake-1-6";

  # INVENTORY: flake.1.7
  light-nix-flake-1-7 =
    assert ((import ../../unattended/default/flake.nix).outputs null).settings == { };
    pass "flake-1-7";

  # INVENTORY: flake.2.1
  light-nix-flake-2-1 =
    assert
      builtins.attrNames self.nixosConfigurations == [
        "ojuny-image-persistent"
        "ojuny-iso"
        "ojuny-iso-aarch64"
        "ojuny-iso-discovery"
        "ojuny-iso-discovery-aarch64"
        "ojuny-iso-offline"
        "ojuny-iso-offline-aarch64"
        "ojuny-unattended"
        "ojuny-unattended-aarch64"
        "ojuny-unattended-discovery"
        "ojuny-unattended-discovery-aarch64"
        "ojuny-unattended-offline"
        "ojuny-unattended-offline-aarch64"
      ];
    pass "flake-2-1";

  # INVENTORY: flake.2.2
  light-nix-flake-2-2 =
    assert lib.all (name: builtins.isAttrs (cfg name).system.build.toplevel) [
      "ojuny-iso"
      "ojuny-iso-discovery"
      "ojuny-unattended"
      "ojuny-unattended-discovery"
      "ojuny-iso-offline"
      "ojuny-image-persistent"
      "ojuny-unattended-offline"
      "ojuny-iso-aarch64"
      "ojuny-iso-discovery-aarch64"
      "ojuny-unattended-aarch64"
      "ojuny-unattended-discovery-aarch64"
      "ojuny-iso-offline-aarch64"
      "ojuny-unattended-offline-aarch64"
    ];
    pass "flake-2-2";

  # INVENTORY: flake.2.3
  light-nix-flake-2-3 =
    assert (cfg "ojuny-iso-offline").isoImage.edition != (cfg "ojuny-iso").isoImage.edition;
    assert
      (cfg "ojuny-unattended-offline").isoImage.edition != (cfg "ojuny-unattended").isoImage.edition;
    pass "flake-2-3";

  # INVENTORY: flake.2.4
  light-nix-flake-2-4 =
    assert builtins.isAttrs (cfg "ojuny-unattended").system.build.toplevel;
    assert builtins.isAttrs (cfg "ojuny-unattended-discovery").system.build.toplevel;
    assert (settingsJson "ojuny-unattended").host == "ojuny";
    pass "flake-2-4";

  # INVENTORY: flake.2.5
  light-nix-flake-2-5 =
    assert ((import ../../unattended/default/flake.nix).outputs null).settings == { };
    assert has "flake.nix"
      "settings = (import ./unattended/default-settings.nix) // (inputs.settings.settings or { });";
    pass "flake-2-5";

  # INVENTORY: flake.3.1
  light-nix-flake-3-1 =
    assert
      builtins.attrNames self.packages.${system} == lib.sort (a: b: a < b) (
        [
          "calamares-ojuny"
          "install-report"
          "ojuny-calamares-extensions"
          "ojuny-iso"
          "ojuny-iso-discovery"
          "ojuny-iso-offline"
          "unattended-iso"
          "unattended-iso-discovery"
          "unattended-iso-offline"
        ]
        ++ lib.optional (system == "x86_64-linux") "ojuny-image-persistent"
      );
    pass "flake-3-1";

  # INVENTORY: flake.3.3
  light-nix-flake-3-3 =
    assert pkg "ojuny-iso" == (cfg "ojuny-iso").system.build.isoImage;
    assert pkg "ojuny-iso-discovery" == (cfg "ojuny-iso-discovery").system.build.isoImage;
    assert pkg "ojuny-iso-offline" == (cfg "ojuny-iso-offline").system.build.isoImage;
    assert pkg "unattended-iso" == (cfg "ojuny-unattended").system.build.isoImage;
    assert pkg "unattended-iso-discovery" == (cfg "ojuny-unattended-discovery").system.build.isoImage;
    assert pkg "unattended-iso-offline" == (cfg "ojuny-unattended-offline").system.build.isoImage;
    pass "flake-3-3";

  # INVENTORY: flake.3.4
  light-nix-flake-3-4 =
    if system == "x86_64-linux" then
      (
        assert
          pkg "ojuny-image-persistent" == (cfg "ojuny-image-persistent").system.build.diskoImagesScript;
        pass "flake-3-4"
      )
    else
      (
        assert !(builtins.hasAttr "ojuny-image-persistent" self.packages.${system});
        pass "flake-3-4"
      );

  # INVENTORY: flake.3.5
  light-nix-flake-3-5 =
    assert has "packages/install-report/pyproject.toml"
      ''install-report = "ojuny_install_report.cli:main"'';
    pass "flake-3-5";

  # INVENTORY: flake.3.6
  light-nix-flake-3-6 =
    assert
      builtins.attrNames self.packages == [
        "aarch64-linux"
        "x86_64-linux"
      ];
    pass "flake-3-6";

  # INVENTORY: flake.4.1
  light-nix-flake-4-1 =
    assert
      builtins.attrNames self.apps.${system} == lib.sort (a: b: a < b) (
        [
          "ci"
          "install-report"
          "make-unattended-iso"
          "update-preload-frontier"
        ]
        ++ lib.optional (system == "x86_64-linux") "make-persistent-image"
      );
    pass "flake-4-1";

  # INVENTORY: flake.4.2
  light-nix-flake-4-2 =
    assert !(builtins.hasAttr "remote-setup" self.apps.${system});
    assert !(builtins.hasAttr "remote-install" self.apps.${system});
    assert !(builtins.hasAttr "prepare-remote-repository" self.apps.${system});
    pass "flake-4-2";

  # INVENTORY: flake.4.3
  light-nix-flake-4-3 =
    assert has "flake.nix" "export OJUNY_INSTALLER_SOURCE=";
    assert has "flake.nix" "pkgs.coreutils";
    assert has "flake.nix" "pkgs.git";
    assert has "flake.nix" "pkgs.mkpasswd";
    assert has "flake.nix" "pkgs.nix";
    assert has "flake.nix" "pkgs.python3";
    pass "flake-4-3";

  # INVENTORY: flake.4.4
  light-nix-flake-4-4 =
    assert has "flake.nix" "export OJUNY_DISKO_IMAGE_SCRIPT=";
    assert has "flake.nix" "pkgs.coreutils";
    assert has "flake.nix" "pkgs.nix";
    assert has "flake.nix" "pkgs.qemu";
    pass "flake-4-4";

  # INVENTORY: flake.4.6
  light-nix-flake-4-6 =
    assert self.apps.${system}.install-report.program == "${pkg "install-report"}/bin/install-report";
    pass "flake-4-6";

  # INVENTORY: flake.5.1
  light-nix-flake-5-1 =
    assert allNames [ "nixfmt" "shellcheck" ] self.devShells.${system}.default.nativeBuildInputs;
    pass "flake-5-1";

  # INVENTORY: flake.5.2
  light-nix-flake-5-2 =
    assert allNames [ "shfmt" "statix" "deadnix" ] self.devShells.${system}.default.nativeBuildInputs;
    pass "flake-5-2";

  # INVENTORY: flake.5.3
  light-nix-flake-5-3 =
    assert anyName "qemu" self.devShells.${system}.default.nativeBuildInputs;
    assert anyName "OVMF" self.devShells.${system}.default.nativeBuildInputs;
    pass "flake-5-3";

  # INVENTORY: flake.5.4
  light-nix-flake-5-4 =
    assert lib.any (name: lib.hasInfix "yaml" (lib.toLower name)) (
      names self.devShells.${system}.default.nativeBuildInputs
    );
    pass "flake-5-4";

  # INVENTORY: flake.5.5
  light-nix-flake-5-5 =
    assert anyName "mkpasswd" self.devShells.${system}.default.nativeBuildInputs;
    pass "flake-5-5";

  # INVENTORY: flake.5.6
  light-nix-flake-5-6 =
    assert allNames [
      "isoburn"
      "squashfs"
      "cpio"
      "gzip"
      "xz"
      "zstd"
      "jq"
    ] self.devShells.${system}.default.nativeBuildInputs;
    pass "flake-5-6";

  # INVENTORY: flake.6.1
  light-nix-flake-6-1 =
    let
      documented = [
        "collect-install-report"
        "debug"
        "default"
        "extensions"
        "flake-structure"
        "format"
        "install-report"
        "module"
        "offline-install-closure"
        "ojuny-progress"
        "unattended"
        "unattended-home"
      ];
      base = lib.filter (
        name:
        !(lib.hasPrefix "light-nix-" name)
        && !(lib.hasPrefix "heavy-" name)
        && !(lib.elem name [
          "compiler-builder"
          "unattended-imports"
        ])
      ) (builtins.attrNames self.checks.${system});
    in
    assert base == documented;
    pass "flake-6-1";

  # INVENTORY: flake.6.5
  light-nix-flake-6-5 =
    assert
      builtins.attrNames self.checks == [
        "aarch64-linux"
        "x86_64-linux"
      ];
    pass "flake-6-5";

  # INVENTORY: flake.7.2
  light-nix-flake-7-2 =
    assert lib.hasInfix "nixfmt" ((self.formatter.${system}).pname or (self.formatter.${system}).name);
    pass "flake-7-2";

  # INVENTORY: flake.7.3
  light-nix-flake-7-3 =
    pkgs.runCommand "light-nix-flake-7-3"
      {
        nativeBuildInputs = [
          pkgs.bash
          pkgs.coreutils
          pkgs.nixfmt
        ];
      }
      ''
        work=$(mktemp -d)
        printf '{\n\n\n  probe = 1;\n}\n' > "$work/misformatted.nix"
        if ${pkgs.nixfmt}/bin/nixfmt --check "$work/misformatted.nix" >/dev/null 2>&1; then
          echo "nixfmt accepted a misformatted file"
          exit 1
        fi
        touch $out
      '';

  # INVENTORY: flake.8.4
  light-nix-flake-8-4 =
    assert (pkg "install-report").version == "0.1.0";
    assert has "flake.nix" "build-system = [ pkgs.python3Packages.setuptools ];";
    pass "flake-8-4";

  # INVENTORY: flake.8.5
  light-nix-flake-8-5 =
    assert has "packages/install-report/pyproject.toml"
      ''install-report = "ojuny_install_report.cli:main"'';
    pass "flake-8-5";

  # INVENTORY: flake.9.1
  light-nix-flake-9-1 =
    assert has "flake.nix" "templatePath = inputs.ojuny-template.outPath;";
    assert has "flake.nix"
      "prepareRepo = (inputs.ojuny-template.packages.\${system} or { }).prepare-repo or null;";
    assert has "flake.nix"
      "regenerateHardware = (inputs.ojuny-template.packages.\${system} or { }).regenerate-hardware or null;";
    assert has "flake.nix"
      "bootorder = (inputs.ojuny-template.packages.\${system} or { }).ojuny-bootorder or null;";
    assert has "flake.nix" "mkpasswd = pkgs.mkpasswd;";
    pass "flake-9-1";

  # INVENTORY: flake.9.3
  light-nix-flake-9-3 =
    assert has "flake.nix" "dont-allow-manual-luks";
    assert has "flake.nix" "calamares-compact-locale.patch";
    assert has "flake.nix" "calamares-partition-note.patch";
    assert has "flake.nix" "calamares-ojuny-esp.patch";
    pass "flake-9-3";

  # INVENTORY: flake.9.4
  light-nix-flake-9-4 =
    assert lib.any (patch: lib.hasInfix "kpmcore-luks2-sector-size.patch" (toString patch)) (
      self.nixosConfigurations.ojuny-iso.pkgs.kdePackages.kpmcore.patches
    );
    pass "flake-9-4";

  # INVENTORY: flake.9.5
  light-nix-flake-9-5 =
    assert has "packages/calamares-ojuny.nix" ''name = "ojuny-install";'';
    assert has "packages/calamares-ojuny.nix" "runtimeInputs = [ calamares ];";
    pass "flake-9-5";

  # INVENTORY: build.1.3
  light-nix-build-1-3 =
    assert has "flake.nix" "export OJUNY_INSTALLER_SOURCE=";
    pass "build-1-3";

  # INVENTORY: iso.1.1
  light-nix-iso-1-1 =
    assert (cfg "ojuny-iso").isoImage.edition == "installer";
    assert (cfg "ojuny-iso").isoImage.volumeID == "OJUNY_INSTALLER";
    assert (cfg "ojuny-iso").image.baseName == "ojuny-installer${nameSuffix}";
    assert lib.hasInfix nameSuffix (cfg "ojuny-iso").image.fileName;
    pass "iso-1-1";

  # INVENTORY: iso.1.2
  light-nix-iso-1-2 =
    let
      revision = (cfg "ojuny-iso").environment.etc."ojuny/template-revision".text;
    in
    assert builtins.isString revision;
    assert revision != "";
    assert has "nixos/iso.nix"
      ''inputs.ojuny-template.rev or inputs.ojuny-template.dirtyRev or "unknown"'';
    pass "iso-1-2";

  # INVENTORY: iso.1.3
  light-nix-iso-1-3 =
    assert (cfg "ojuny-iso").ojuny.gpu == "none";
    assert (cfg "ojuny-iso").ojuny.plymouth.enable == false;
    assert (cfg "ojuny-iso").services.displayManager.autoLogin.enable == true;
    assert (cfg "ojuny-iso").services.displayManager.autoLogin.user == "nixos";
    assert (cfg "ojuny-iso").services.displayManager.defaultSession == "ojuny";
    pass "iso-1-3";

  # INVENTORY: iso.1.4
  light-nix-iso-1-4 =
    assert !((cfg "ojuny-iso").environment.etc ? "ojuny/offline");
    assert !((cfg "ojuny-iso").environment.etc ? "ojuny/discovery");
    pass "iso-1-4";

  # INVENTORY: iso.1.5
  light-nix-iso-1-5 =
    assert allNames [
      "nix-output-monitor"
      "cryptsetup"
      "mkpasswd"
      "nixos-facter"
      "ojuny-install"
    ] (cfg "ojuny-iso").environment.systemPackages;
    pass "iso-1-5";

  # INVENTORY: iso.1.7
  light-nix-iso-1-7 =
    let
      rules = (cfg "ojuny-iso").desktop.ojuny.mango.rules.window_rule;
      bind = (cfg "ojuny-iso").desktop.ojuny.mango.binds.common.focusDown;
    in
    assert lib.any (
      rule:
      (rule.title or "") == "Ojuny Installer" && (rule.width or 0) == 0.8 && (rule.height or 0) == 0.8
    ) rules;
    assert bind.args == "ghostty";
    assert
      bind.modifier == [
        "CTRL"
        "ALT"
      ];
    assert bind.keys == [ "delete" ];
    pass "iso-1-7";

  # INVENTORY: iso.1.8
  light-nix-iso-1-8 =
    assert (cfg "ojuny-iso").time.timeZone == "UTC";
    assert (cfg "ojuny-iso").i18n.supportedLocales == [ "all" ];
    pass "iso-1-8";

  # INVENTORY: iso.1.9
  light-nix-iso-1-9 =
    assert has "nixos/iso.nix" "./live-media-eject.nix";
    assert has "nixos/iso.nix" "./debug.nix";
    pass "iso-1-9";

  # INVENTORY: iso.2.1
  light-nix-iso-2-1 =
    let
      service = (cfg "ojuny-iso-discovery").services.nix-cache-discovery;
    in
    assert service.enable == true;
    assert service.exclusive == true;
    assert service.port == 5055;
    assert service.discovery.interval == 60;
    assert service.discovery.timeout == 2000;
    assert service.proxy.wait == 240;
    pass "iso-2-1";

  # INVENTORY: iso.2.2
  light-nix-iso-2-2 =
    assert (cfg "ojuny-iso-discovery").isoImage.edition == "installer-discovery";
    assert (cfg "ojuny-iso-discovery").isoImage.volumeID == "OJUNY_DISCOVERY";
    assert (cfg "ojuny-iso-discovery").image.baseName == "ojuny-discovery${nameSuffix}";
    pass "iso-2-2";

  # INVENTORY: iso.2.3
  light-nix-iso-2-3 =
    let
      settings = (cfg "ojuny-iso-discovery").nix.settings;
    in
    assert settings."connect-timeout" == 30;
    assert settings."download-attempts" == 10;
    assert settings."stalled-download-timeout" == 600;
    pass "iso-2-3";

  # INVENTORY: iso.2.4
  light-nix-iso-2-4 =
    let
      config = cfg "ojuny-iso-discovery";
    in
    assert config.documentation.enable == false;
    assert config.documentation.man.enable == false;
    assert config.documentation.doc.enable == false;
    assert config.documentation.nixos.enable == false;
    assert allNames [ "gparted" "nano" ] config.environment.defaultPackages;
    pass "iso-2-4";

  # INVENTORY: iso.2.5
  light-nix-iso-2-5 =
    assert
      (cfg "ojuny-iso-discovery").i18n.supportedLocales == [
        "en_US.UTF-8/UTF-8"
        "nl_NL.UTF-8/UTF-8"
      ];
    pass "iso-2-5";

  # INVENTORY: iso.2.7
  light-nix-iso-2-7 =
    assert (cfg "ojuny-iso-discovery").environment.etc ? "ojuny/discovery";
    assert (cfg "ojuny-iso-discovery").environment.etc."ojuny/discovery".text == "";
    pass "iso-2-7";

  # INVENTORY: iso.2.8
  light-nix-iso-2-8 =
    assert (cfg "ojuny-iso-discovery").programs.partition-manager.enable == false;
    assert (cfg "ojuny-iso-discovery").services.udisks2.enable == true;
    assert (cfg "ojuny-iso-discovery").services.upower.enable == true;
    pass "iso-2-8";

  # INVENTORY: iso.3.1
  light-nix-iso-3-1 =
    assert has "nixos/unattended.nix" "installation-cd-minimal.nix";
    assert has "nixos/unattended.nix" "qemu-guest.nix";
    assert has "nixos/unattended.nix" "./live-media-eject.nix";
    assert has "nixos/unattended.nix" "./unattended-common.nix";
    assert has "nixos/unattended.nix" "./preload.nix";
    assert !(has "nixos/unattended.nix" "./offline.nix");
    assert !(has "nixos/unattended.nix" "nix-cache-discovery");
    pass "iso-3-1";

  # INVENTORY: iso.3.2
  light-nix-iso-3-2 =
    assert (cfg "ojuny-unattended").isoImage.edition == "unattended";
    assert (cfg "ojuny-unattended").image.baseName == "ojuny-unattended${nameSuffix}";
    assert (cfg "ojuny-unattended").isoImage.makeBiosBootable == (system == "x86_64-linux");
    pass "iso-3-2";

  # INVENTORY: iso.3.3
  light-nix-iso-3-3 =
    let
      unit = (cfg "ojuny-unattended").systemd.services.ojuny-unattended-install;
    in
    assert lib.elem "network-online.target" unit.wants;
    assert lib.elem "network-online.target" unit.after;
    pass "iso-3-3";

  # INVENTORY: iso.3.4
  light-nix-iso-3-4 =
    assert !((cfg "ojuny-unattended").systemd.services ? "nix-cache-discovery");
    pass "iso-3-4";

  # INVENTORY: iso.3.5
  light-nix-iso-3-5 =
    assert !((cfg "ojuny-unattended").environment.etc ? "ojuny/offline");
    assert !((cfg "ojuny-unattended").environment.etc ? "ojuny/discovery");
    pass "iso-3-5";

  # INVENTORY: iso.4.1
  light-nix-iso-4-1 =
    let
      service = (cfg "ojuny-unattended-discovery").services.nix-cache-discovery;
    in
    assert service.port == 5055;
    assert service.discovery.interval == 60;
    assert service.discovery.timeout == 2000;
    assert service.proxy.wait == 240;
    pass "iso-4-1";

  # INVENTORY: iso.4.2
  light-nix-iso-4-2 =
    assert (cfg "ojuny-unattended-discovery").environment.etc ? "ojuny/discovery";
    assert (cfg "ojuny-unattended-discovery").environment.etc."ojuny/discovery".text == "";
    pass "iso-4-2";

  # INVENTORY: iso.4.3
  light-nix-iso-4-3 =
    assert (cfg "ojuny-unattended-discovery").isoImage.edition == "unattended-discovery";
    assert (cfg "ojuny-unattended-discovery").isoImage.volumeID == "OJUNY_UNATTENDED_DISCOVERY";
    assert
      (cfg "ojuny-unattended-discovery").image.baseName == "ojuny-unattended-discovery${nameSuffix}";
    pass "iso-4-3";

  # INVENTORY: iso.4.4
  light-nix-iso-4-4 =
    let
      config = cfg "ojuny-unattended-discovery";
      unit = config.systemd.services.ojuny-unattended-install;
    in
    assert config.documentation.enable == false;
    assert config.documentation.man.enable == false;
    assert config.documentation.doc.enable == false;
    assert config.documentation.nixos.enable == false;
    assert config.isoImage.makeBiosBootable == (system == "x86_64-linux");
    assert lib.elem "network-online.target" unit.wants;
    assert lib.elem "network-online.target" unit.after;
    pass "iso-4-4";

  # INVENTORY: iso.4.5
  light-nix-iso-4-5 =
    let
      settings = (cfg "ojuny-unattended-discovery").nix.settings;
    in
    assert settings."connect-timeout" == 30;
    assert settings."download-attempts" == 10;
    assert settings."stalled-download-timeout" == 600;
    pass "iso-4-5";

  # INVENTORY: iso.5.1
  light-nix-iso-5-1 =
    assert has "nixos/full-iso.nix" "installation-cd-graphical-base.nix";
    assert has "nixos/full-iso.nix" "./full-system.nix";
    assert has "nixos/full-iso.nix" "./offline.nix";
    assert has "nixos/full-iso.nix" "./live-media-eject.nix";
    assert has "nixos/full-iso.nix" "./debug.nix";
    pass "iso-5-1";

  # INVENTORY: iso.5.2
  light-nix-iso-5-2 =
    assert (cfg "ojuny-iso-offline").isoImage.edition == "installer-offline";
    assert (cfg "ojuny-iso-offline").isoImage.volumeID == "OJUNY_OFFLINE";
    assert (cfg "ojuny-iso-offline").image.baseName == "ojuny-offline${nameSuffix}";
    pass "iso-5-2";

  # INVENTORY: iso.5.3
  light-nix-iso-5-3 =
    assert (cfg "ojuny-iso-offline").environment.etc ? "ojuny/offline";
    pass "iso-5-3";

  # INVENTORY: iso.5.4
  light-nix-iso-5-4 =
    let
      contents = (cfg "ojuny-iso-offline").isoImage.storeContents;
    in
    assert allNames (
      [
        "stdenv"
        "base16-schemes"
      ]
      ++ lib.optionals (system == "x86_64-linux") [
        "microcode-intel"
        "amd-ucode"
      ]
    ) contents;
    assert anyName "nixos-system" contents;
    assert (system == "x86_64-linux") || !(anyName "microcode" contents);
    pass "iso-5-4";

  # INVENTORY: iso.5.5
  light-nix-iso-5-5 =
    let
      lines = nonEmptyLines (cfg "ojuny-iso-offline").environment.etc."ojuny/target-toplevels".text;
    in
    assert lib.length lines == (if system == "x86_64-linux" then 5 else 3);
    assert lib.all (line: lib.hasPrefix "/nix/store/" line) lines;
    pass "iso-5-5";

  # INVENTORY: iso.5.7
  light-nix-iso-5-7 =
    assert (cfg "ojuny-iso-offline").ojuny.gpu == "none";
    assert (cfg "ojuny-iso-offline").ojuny.plymouth.enable == false;
    assert (cfg "ojuny-iso-offline").programs.partition-manager.enable == true;
    pass "iso-5-7";

  # INVENTORY: iso.6.1
  light-nix-iso-6-1 =
    assert has "nixos/full-unattended.nix" "installation-cd-minimal.nix";
    assert has "nixos/full-unattended.nix" "qemu-guest.nix";
    assert has "nixos/full-unattended.nix" "./full-system.nix";
    assert has "nixos/full-unattended.nix" "./offline.nix";
    assert has "nixos/full-unattended.nix" "./live-media-eject.nix";
    assert has "nixos/full-unattended.nix" "./unattended-common.nix";
    pass "iso-6-1";

  # INVENTORY: iso.6.2
  light-nix-iso-6-2 =
    assert (cfg "ojuny-unattended-offline").isoImage.edition == "unattended-offline";
    assert (cfg "ojuny-unattended-offline").isoImage.volumeID == "OJUNY_UNATTENDED";
    assert (cfg "ojuny-unattended-offline").image.baseName == "ojuny-unattended-offline${nameSuffix}";
    assert (cfg "ojuny-unattended-offline").isoImage.makeBiosBootable == (system == "x86_64-linux");
    pass "iso-6-2";

  # INVENTORY: iso.6.3
  light-nix-iso-6-3 =
    let
      lines =
        nonEmptyLines
          (cfg "ojuny-unattended-offline").environment.etc."ojuny/target-toplevels".text;
    in
    assert lib.length lines == (if system == "x86_64-linux" then 6 else 4);
    assert lib.all (line: lib.hasPrefix "/nix/store/" line) lines;
    pass "iso-6-3";

  # INVENTORY: iso.6.4
  light-nix-iso-6-4 =
    let
      contents = (cfg "ojuny-unattended-offline").isoImage.storeContents;
    in
    assert allNames (
      [
        "stdenv"
        "base16-schemes"
        "efibootmgr"
        "fish"
        "locales"
      ]
      ++ lib.optionals (system == "x86_64-linux") [
        "microcode-intel"
        "amd-ucode"
        "grub"
      ]
    ) contents;
    assert (system == "x86_64-linux") || !(anyName "microcode" contents);
    pass "iso-6-4";

  # INVENTORY: iso.6.5
  light-nix-iso-6-5 =
    assert (cfg "ojuny-unattended-offline").programs.dms-greeter.enable == false;
    assert (cfg "ojuny-unattended-offline").ojuny.gpu == "none";
    pass "iso-6-5";

  # INVENTORY: iso.6.6
  light-nix-iso-6-6 =
    let
      unit = (cfg "ojuny-unattended-offline").systemd.services.ojuny-unattended-install;
    in
    assert lib.elem "network-online.target" unit.wants;
    assert lib.elem "network-online.target" unit.after;
    pass "iso-6-6";

  # INVENTORY: iso.7.1
  light-nix-iso-7-1 =
    assert lib.all (name: has "nixos/full-system.nix" name) [
      "system-configuration"
      "system-facter"
      "system-hardware-profile"
      "system-networking"
      "system-bluetooth"
      "system-graphics"
      "system-plymouth"
      "system-power"
      "system-lock"
      "system-accessibility"
      "system-nixsettings"
      "system-updates"
      "system-first-boot"
    ];
    pass "iso-7-1";

  # INVENTORY: iso.7.2
  light-nix-iso-7-2 =
    assert has "nixos/full-system.nix" "users-commonsettings";
    assert has "nixos/full-system.nix" "users";
    assert has "nixos/full-system.nix" "desktop-mango";
    assert has "nixos/full-system.nix" "applications-applist";
    pass "iso-7-2";

  # INVENTORY: iso.7.3
  light-nix-iso-7-3 =
    assert lib.length (cfg "ojuny-iso-offline").home-manager.sharedModules >= 11;
    assert lib.all (name: has "nixos/full-system.nix" name) [
      "stylix-colors"
      "users-user-editor"
      "applications-browser"
      "applications-obsidian"
      "applications-vesktop"
      "applications-terminal-ghostty"
      "applications-terminal-btop"
      "applications-terminal-fastfetch"
      "desktop-screensaver"
      "applications-webapps"
      "dux-tools"
    ];
    pass "iso-7-3";

  # INVENTORY: iso.7.4
  light-nix-iso-7-4 =
    assert !(has "nixos/full-system.nix" "iso.nix");
    assert !(has "nixos/full-system.nix" "debug.nix");
    pass "iso-7-4";

  # INVENTORY: iso.8.1
  light-nix-iso-8-1 =
    let
      unit = (cfg "ojuny-iso").systemd.services.ojuny-live-media-eject;
    in
    assert lib.elem "final.target" unit.wantedBy;
    assert lib.elem "final.target" unit.before;
    assert lib.elem "shutdown.target" unit.after;
    assert lib.elem "umount.target" unit.after;
    pass "iso-8-1";

  # INVENTORY: iso.8.2
  light-nix-iso-8-2 =
    let
      unit = (cfg "ojuny-iso").systemd.services.ojuny-live-media-eject;
    in
    assert unit.unitConfig.DefaultDependencies == false;
    assert unit.serviceConfig.Type == "oneshot";
    assert unit.serviceConfig.RemainAfterExit == true;
    assert unit.serviceConfig.TimeoutStartSec == "infinity";
    pass "iso-8-2";

  # INVENTORY: iso.8.6
  light-nix-iso-8-6 =
    assert lib.all (name: (cfg name).systemd.services ? ojuny-live-media-eject) [
      "ojuny-iso"
      "ojuny-iso-discovery"
      "ojuny-iso-offline"
      "ojuny-unattended"
      "ojuny-unattended-discovery"
      "ojuny-unattended-offline"
    ];
    pass "iso-8-6";

  # INVENTORY: iso.9.1
  light-nix-iso-9-1 =
    assert (cfg "ojuny-iso").services.openssh.settings.PermitRootLogin == "prohibit-password";
    assert lib.elem 22 (cfg "ojuny-iso").networking.firewall.allowedTCPPorts;
    pass "iso-9-1";

  # INVENTORY: iso.9.2
  light-nix-iso-9-2 =
    let
      users = (cfg "ojuny-iso").users.users;
    in
    assert users.nixos.openssh.authorizedKeys.keys != [ ];
    assert users.root.openssh.authorizedKeys.keys != [ ];
    assert lib.any (
      key: lib.elem key users.root.openssh.authorizedKeys.keys
    ) users.nixos.openssh.authorizedKeys.keys;
    pass "iso-9-2";

  # INVENTORY: iso.9.3
  light-nix-iso-9-3 =
    assert allNames [
      "btrfs-progs"
      "cryptsetup"
      "gptfdisk"
      "nvme-cli"
      "testdisk"
    ] (cfg "ojuny-iso").environment.systemPackages;
    pass "iso-9-3";

  # INVENTORY: iso.9.4
  light-nix-iso-9-4 =
    assert allNames [
      "htop"
      "lsof"
      "strace"
      "tmux"
      "ripgrep"
    ] (cfg "ojuny-iso").environment.systemPackages;
    pass "iso-9-4";

  # INVENTORY: iso.9.5
  light-nix-iso-9-5 =
    assert has "nixos/iso.nix" "./debug.nix";
    assert has "nixos/discovery-iso.nix" "./debug.nix";
    assert has "nixos/full-iso.nix" "./debug.nix";
    assert has "nixos/unattended-common.nix" "./debug.nix";
    pass "iso-9-5";

  # INVENTORY: iso.10.1
  light-nix-iso-10-1 =
    let
      unit = (cfg "ojuny-iso").systemd.user.services.ojuny-install;
    in
    assert lib.elem "graphical-session.target" unit.after;
    assert has "nixos/iso.nix" "systemctl --user start ojuny-install.service";
    pass "iso-10-1";

  # INVENTORY: iso.10.2
  light-nix-iso-10-2 =
    let
      service = (cfg "ojuny-iso").systemd.user.services.ojuny-install.serviceConfig;
    in
    assert lib.hasSuffix "/bin/ojuny-install" service.ExecStart;
    assert service.Restart == "on-failure";
    assert service.RestartSec == 2;
    pass "iso-10-2";

  # INVENTORY: iso.10.3
  light-nix-iso-10-3 =
    assert
      (cfg "ojuny-iso").systemd.user.services.ojuny-install.environment.QT_QPA_PLATFORM == "wayland;xcb";
    pass "iso-10-3";

  # INVENTORY: iso.10.4
  light-nix-iso-10-4 =
    assert (cfg "ojuny-iso-discovery").systemd.user.services ? ojuny-install;
    assert (cfg "ojuny-iso-offline").systemd.user.services ? ojuny-install;
    pass "iso-10-4";

  # INVENTORY: iso.10.5
  light-nix-iso-10-5 =
    assert !((cfg "ojuny-unattended").systemd.user.services ? ojuny-install);
    assert !((cfg "ojuny-unattended-offline").systemd.user.services ? ojuny-install);
    pass "iso-10-5";

  # INVENTORY: calamares.1.1
  light-nix-calamares-1-1 =
    assert (pkg "ojuny-calamares-extensions").name == "ojuny-calamares-extensions-0.1.0";
    assert has "packages/ojuny-calamares-extensions/default.nix" "stdenvNoCC.mkDerivation";
    pass "calamares-1-1";

  # INVENTORY: calamares.1.9
  light-nix-calamares-1-9 =
    assert (pkg "ojuny-calamares-extensions").meta.license.shortName == "mit";
    assert (pkg "ojuny-calamares-extensions").meta.platforms == lib.platforms.linux;
    pass "calamares-1-9";

  # INVENTORY: calamares.2.1
  light-nix-calamares-2-1 =
    assert (pkg "calamares-ojuny").name == "ojuny-install";
    assert has "packages/calamares-ojuny.nix" "runtimeInputs = [ calamares ];";
    pass "calamares-2-1";

  # INVENTORY: unattended.1.1
  light-nix-unattended-1-1 =
    let
      unit = (cfg "ojuny-unattended").systemd.services.ojuny-unattended-install;
    in
    assert lib.elem "multi-user.target" unit.wantedBy;
    assert lib.elem "local-fs.target" unit.after;
    assert lib.elem "getty@tty1.service" unit.conflicts;
    pass "unattended-1-1";

  # INVENTORY: unattended.1.2
  light-nix-unattended-1-2 =
    let
      service = (cfg "ojuny-unattended").systemd.services.ojuny-unattended-install.serviceConfig;
    in
    assert service.Type == "oneshot";
    assert service.TTYPath == "/dev/tty1";
    assert service.StandardInput == "tty-force";
    assert service.StandardOutput == "journal+console";
    assert service.StandardError == "journal+console";
    assert service.TimeoutStartSec == "0";
    assert service.RemainAfterExit == true;
    pass "unattended-1-2";

  # INVENTORY: unattended.1.3
  light-nix-unattended-1-3 =
    assert lib.hasSuffix "/bin/python3 /etc/ojuny/install.py"
      (cfg "ojuny-unattended").systemd.services.ojuny-unattended-install.serviceConfig.ExecStart;
    pass "unattended-1-3";

  # INVENTORY: unattended.1.4
  light-nix-unattended-1-4 =
    assert allNames [
      "disko"
      "prepare-repo"
      "regenerate-hardware"
      "nixos-facter"
      "nix"
      "nixos-install-tools"
    ] (cfg "ojuny-unattended").systemd.services.ojuny-unattended-install.path;
    pass "unattended-1-4";

  # INVENTORY: unattended.1.5
  light-nix-unattended-1-5 =
    assert lib.all (name: (cfg name).systemd.services ? ojuny-unattended-install) [
      "ojuny-unattended"
      "ojuny-unattended-discovery"
      "ojuny-unattended-offline"
    ];
    pass "unattended-1-5";

  # INVENTORY: unattended.2.1
  light-nix-unattended-2-1 =
    let
      settings = settingsJson "ojuny-unattended";
    in
    assert settings.mode == "bundled";
    assert settings.disk == "auto";
    assert settings.firmware == "auto";
    assert settings.host == "ojuny";
    assert settings.username == "user";
    assert settings.fullName == "Primary account";
    assert settings.shell == "";
    assert settings.timezone == "UTC";
    assert settings.locale == "en_US.UTF-8";
    assert settings.keymap == "us";
    pass "unattended-2-1";

  # INVENTORY: unattended.2.2
  light-nix-unattended-2-2 =
    let
      settings = settingsJson "ojuny-unattended";
    in
    assert settings.hashedPassword == null;
    assert settings.encryption.passphrase == null;
    assert settings.sshKeys == [ ];
    assert settings.encryption.enable == false;
    assert settings.swapSize == "0";
    assert settings.cloneRelative == "repos/nix-flake";
    assert settings.stateVersion == "26.11";
    assert settings.confirmSeconds == 10;
    assert settings.finalAction == "reboot";
    pass "unattended-2-2";

  # INVENTORY: unattended.2.3
  light-nix-unattended-2-3 =
    assert has "flake.nix" "// (inputs.settings.settings or { })";
    pass "unattended-2-3";

  # INVENTORY: unattended.2.4
  light-nix-unattended-2-4 =
    assert has "flake.nix" "// (inputs.settings.settings or { })";
    assert !(has "flake.nix" "lib.filterAttrs");
    pass "unattended-2-4";

  # INVENTORY: unattended.2.5
  light-nix-unattended-2-5 =
    assert (cfg "ojuny-unattended").environment.etc."ojuny/settings.json".mode == "0600";
    assert builtins.isAttrs (settingsJson "ojuny-unattended");
    pass "unattended-2-5";

  # INVENTORY: unattended.3.1
  light-nix-unattended-3-1 =
    assert has "nixos/unattended-common.nix" "unattended.disk must be auto or a /dev path";
    assert has "nixos/unattended-common.nix" ''lib.hasPrefix "/dev/" settings.disk'';
    pass "unattended-3-1";

  # INVENTORY: unattended.3.2
  light-nix-unattended-3-2 =
    assert has "nixos/unattended-common.nix" "unattended.firmware must be auto, efi or bios";
    pass "unattended-3-2";

  # INVENTORY: unattended.3.3
  light-nix-unattended-3-3 =
    assert has "nixos/unattended-common.nix" "unattended.mode must be custom or bundled";
    assert
      has "nixos/unattended-common.nix" ''"custom"'' && has "nixos/unattended-common.nix" ''"bundled"'';
    pass "unattended-3-3";

  # INVENTORY: unattended.3.4
  light-nix-unattended-3-4 =
    assert has "nixos/unattended-common.nix" "unattended.finalAction must be reboot or poweroff";
    pass "unattended-3-4";

  # INVENTORY: unattended.3.5
  light-nix-unattended-3-5 =
    assert has "nixos/unattended-common.nix"
      "unattended.encryption.passphrase is required when encryption is enabled";
    pass "unattended-3-5";

  # INVENTORY: unattended.3.6
  light-nix-unattended-3-6 =
    assert has "nixos/unattended-common.nix"
      "!encryptionEnabled || (settings.encryption.passphrase or null) != null";
    pass "unattended-3-6";

  # INVENTORY: unattended.3.7
  light-nix-unattended-3-7 =
    assert has "nixos/unattended-common.nix" "assertions = [";
    assert has "nixos/unattended-common.nix" "unattended.disk must be auto or a /dev path";
    pass "unattended-3-7";

  # INVENTORY: unattended.4.1
  light-nix-unattended-4-1 =
    let
      diskText = (cfg "ojuny-unattended").environment.etc."ojuny/disk-config.nix".text;
    in
    assert lib.hasInfix ''type = "EF00"'' diskText;
    assert lib.hasInfix ''size = "4G"'' diskText;
    assert lib.hasInfix ''mountpoint = "/boot"'' diskText;
    assert lib.hasInfix ''"umask=0077"'' diskText;
    assert lib.hasInfix ''size = "100%"'' diskText;
    assert (system == "x86_64-linux") == (lib.hasInfix ''type = "EF02"'' diskText);
    assert (system != "x86_64-linux") || (lib.hasInfix ''size = "1M"'' diskText);
    pass "unattended-4-1";

  # INVENTORY: unattended.4.2
  light-nix-unattended-4-2 =
    assert has "nixos/unattended-common.nix"
      ''if settings.disk == "auto" then "@OJUNY_DISK@" else settings.disk'';
    assert lib.hasInfix "@OJUNY_DISK@"
      (cfg "ojuny-unattended").environment.etc."ojuny/disk-config.nix".text;
    pass "unattended-4-2";

  # INVENTORY: unattended.4.3
  light-nix-unattended-4-3 =
    assert has "nixos/unattended-common.nix" ''type = "luks";'';
    assert has "nixos/unattended-common.nix" ''name = "cryptroot";'';
    assert has "nixos/unattended-common.nix" "allowDiscards = true;";
    assert has "nixos/unattended-common.nix" ''passwordFile = "/etc/ojuny/luks.key";'';
    pass "unattended-4-3";

  # INVENTORY: unattended.4.4
  light-nix-unattended-4-4 =
    let
      diskText = (cfg "ojuny-unattended").environment.etc."ojuny/disk-config.nix".text;
    in
    assert lib.hasInfix ''type = "filesystem"'' diskText;
    assert lib.hasInfix ''format = "ext4"'' diskText;
    assert lib.hasInfix ''mountpoint = "/"'' diskText;
    assert !(lib.hasInfix ''type = "luks"'' diskText);
    pass "unattended-4-4";

  # INVENTORY: unattended.4.5
  light-nix-unattended-4-5 =
    assert has "nixos/unattended-common.nix" ''settings.swapSize != null && settings.swapSize != "0"'';
    assert has "nixos/unattended-common.nix" "priority = 3;";
    assert
      !(lib.hasInfix ''type = "swap"''
        (cfg "ojuny-unattended").environment.etc."ojuny/disk-config.nix".text
      );
    pass "unattended-4-5";

  # INVENTORY: unattended.4.6
  light-nix-unattended-4-6 =
    assert (cfg "ojuny-unattended").environment.etc ? "ojuny/disk-config.nix";
    pass "unattended-4-6";

  # INVENTORY: unattended.5.1
  light-nix-unattended-5-1 =
    assert has "nixos/unattended-common.nix"
      ''environment.etc."ojuny/luks.key" = lib.mkIf encryptionEnabled'';
    assert has "nixos/unattended-common.nix" ''mode = "0600";'';
    assert has "nixos/unattended-common.nix" "text = settings.encryption.passphrase;";
    pass "unattended-5-1";

  # INVENTORY: unattended.5.2
  light-nix-unattended-5-2 =
    assert !((cfg "ojuny-unattended").environment.etc ? "ojuny/luks.key");
    pass "unattended-5-2";

  # INVENTORY: unattended.5.3
  light-nix-unattended-5-3 =
    assert has "nixos/unattended-common.nix" ''passwordFile = "/etc/ojuny/luks.key";'';
    pass "unattended-5-3";

  # INVENTORY: unattended.5.4
  light-nix-unattended-5-4 =
    assert has "nixos/unattended-common.nix"
      "unattended.encryption.passphrase is required when encryption is enabled";
    pass "unattended-5-4";

  # INVENTORY: unattended.6.1
  light-nix-unattended-6-1 =
    assert
      toString (cfg "ojuny-unattended").environment.etc."ojuny/flake".source
      == toString inputs.ojuny-template.outPath;
    pass "unattended-6-1";

  # INVENTORY: unattended.6.2
  light-nix-unattended-6-2 =
    assert (cfg "ojuny-unattended").environment.etc."ojuny/template-revision".text != "";
    pass "unattended-6-2";

  # INVENTORY: unattended.6.3
  light-nix-unattended-6-3 =
    assert (cfg "ojuny-unattended").environment.etc ? "ojuny/install.py";
    assert (cfg "ojuny-unattended").environment.etc ? "ojuny/flake_structure.py";
    assert (cfg "ojuny-unattended").environment.etc ? "ojuny/collect_install_report.py";
    pass "unattended-6-3";

  # INVENTORY: unattended.6.4
  light-nix-unattended-6-4 =
    assert (cfg "ojuny-unattended").environment.etc."ojuny/settings.json".mode == "0600";
    assert (settingsJson "ojuny-unattended").disk == "auto";
    pass "unattended-6-4";

  # INVENTORY: unattended.6.5
  light-nix-unattended-6-5 =
    assert (cfg "ojuny-unattended-offline").environment.etc ? "ojuny/offline";
    assert !((cfg "ojuny-unattended-offline").environment.etc ? "ojuny/discovery");
    assert (cfg "ojuny-unattended-discovery").environment.etc ? "ojuny/discovery";
    assert !((cfg "ojuny-unattended-discovery").environment.etc ? "ojuny/offline");
    assert !((cfg "ojuny-unattended").environment.etc ? "ojuny/offline");
    assert !((cfg "ojuny-unattended").environment.etc ? "ojuny/discovery");
    pass "unattended-6-5";

  # INVENTORY: unattended.6.6
  light-nix-unattended-6-6 =
    assert has "nixos/unattended-install.py" ''FLAKE_SOURCE = "/etc/ojuny/flake"'';
    assert has "nixos/unattended-install.py" ''os.path.join(MOUNT, "home", username, clone_relative)'';
    pass "unattended-6-6";

  # INVENTORY: unattended.10.5
  light-nix-unattended-10-5 =
    let
      diskText = (cfg "ojuny-unattended").environment.etc."ojuny/disk-config.nix".text;
    in
    assert lib.hasInfix "EF00" diskText;
    assert (system == "x86_64-linux") == (lib.hasInfix "EF02" diskText);
    pass "unattended-10-5";

  # INVENTORY: offline.1.1
  light-nix-offline-1-1 =
    let
      lines = nonEmptyLines (cfg "ojuny-iso-offline").environment.etc."ojuny/flake-inputs".text;
    in
    assert lib.length lines > 0;
    assert lib.head lines == toString inputs.ojuny-template.outPath;
    pass "offline-1-1";

  # INVENTORY: offline.1.2
  light-nix-offline-1-2 =
    assert has "nixos/offline.nix" "node ? locked && node.locked ? narHash";
    pass "offline-1-2";

  # INVENTORY: offline.1.3
  light-nix-offline-1-3 =
    assert has "nixos/offline.nix" "if locked ? dir then";
    assert has "nixos/offline.nix" "removeAttrs locked";
    assert has "nixos/offline.nix" ''"dir"'';
    assert has "nixos/offline.nix" ''"narHash"'';
    assert has "nixos/offline.nix" "builtins.fetchTree";
    pass "offline-1-3";

  # INVENTORY: offline.1.4
  light-nix-offline-1-4 =
    assert has "nixos/offline.nix" "builtins.fetchTree locked";
    pass "offline-1-4";

  # INVENTORY: offline.1.5
  light-nix-offline-1-5 =
    assert has "nixos/offline.nix" "node ? locked && node.locked ? narHash";
    assert has "nixos/offline.nix" "builtins.filter";
    pass "offline-1-5";

  # INVENTORY: offline.1.6
  light-nix-offline-1-6 =
    let
      value = (cfg "ojuny-iso-offline").environment.etc."ojuny/flake-inputs".text;
      lines = nonEmptyLines value;
    in
    assert lib.hasSuffix "\n" value;
    assert lib.all (line: lib.hasPrefix "/nix/store/" line) lines;
    pass "offline-1-6";

  # INVENTORY: offline.2.1
  light-nix-offline-2-1 =
    let
      settings = (cfg "ojuny-iso-offline").nix.settings;
    in
    assert settings.substituters == [ ];
    assert settings.extra-substituters == [ ];
    assert settings.trusted-substituters == [ ];
    pass "offline-2-1";

  # INVENTORY: offline.2.2
  light-nix-offline-2-2 =
    assert (cfg "ojuny-iso-offline").nix.settings.flake-registry == "";
    pass "offline-2-2";

  # INVENTORY: offline.2.3
  light-nix-offline-2-3 =
    assert builtins.isAttrs (cfg "ojuny-iso-offline").system.build.toplevel;
    assert (cfg "ojuny-iso-offline").nix.settings.substituters == [ ];
    pass "offline-2-3";

  # INVENTORY: offline.2.4
  light-nix-offline-2-4 =
    assert (cfg "ojuny-iso-offline").environment.etc ? "ojuny/offline";
    assert (cfg "ojuny-unattended-offline").environment.etc ? "ojuny/offline";
    assert !((cfg "ojuny-iso").environment.etc ? "ojuny/offline");
    assert !((cfg "ojuny-iso-discovery").environment.etc ? "ojuny/offline");
    pass "offline-2-4";

  # INVENTORY: offline.3.1
  light-nix-offline-3-1 =
    let
      contents = (cfg "ojuny-iso-offline").isoImage.storeContents;
    in
    assert lib.any (value: toString value == toString inputs.ojuny-template.outPath) contents;
    assert lib.length contents > 5;
    pass "offline-3-1";

  # INVENTORY: offline.3.2
  light-nix-offline-3-2 =
    assert (cfg "ojuny-iso-offline").isoImage.compressImage == false;
    pass "offline-3-2";

  # INVENTORY: offline.3.3
  light-nix-offline-3-3 =
    assert
      (cfg "ojuny-iso-offline").isoImage.squashfsCompression
      == (if system == "x86_64-linux" then "xz -Xbcj x86 -Xdict-size 100%" else "xz -Xdict-size 100%");
    pass "offline-3-3";

  # INVENTORY: offline.4.1
  light-nix-offline-4-1 =
    let
      option = (self.nixosConfigurations.ojuny-iso-offline).options.ojuny.preloadPaths;
    in
    assert option.default == [ ];
    assert lib.hasInfix "list" (option.type.name or "");
    assert lib.hasInfix "offline ISO" (option.description or "");
    pass "offline-4-1";

  # INVENTORY: offline.4.2
  light-nix-offline-4-2 =
    assert lib.all (output: has "nixos/preload.nix" output) [
      "out"
      "bin"
      "dev"
      "lib"
      "man"
      "info"
      "devdoc"
      "getent"
      "static"
    ];
    pass "offline-4-2";

  # INVENTORY: offline.4.3
  light-nix-offline-4-3 =
    assert lib.all (name: has "nixos/preload.nix" name) [
      "stdenv"
      "bash"
      "coreutils"
      "glibc"
      "gcc"
      "binutils"
      "systemd"
      "curl"
      "jq"
      "gtk3"
      "krb5"
      "cups"
      "ffmpeg"
      "shellcheck"
      "libressl"
      "texinfo"
      "libcap"
      "libcap_ng"
      "kmod"
      "cpio"
      "gzip"
      "xz"
      "zstd"
      "gnutar"
      "patchelf"
      "perl"
      "python3"
      "makeWrapper"
      "pkg-config"
      "meson"
      "ninja"
      "cmake"
      "linux-firmware"
      "dieHook"
      "ghc"
      "hscolour"
      "haskellPackages.hscolour"
      "haskellPackages.hostname"
      "hostname"
      "removeReferencesTo"
    ];
    pass "offline-4-3";

  # INVENTORY: offline.4.4
  light-nix-offline-4-4 =
    assert has "nixos/preload.nix" "lib.unique";
    pass "offline-4-4";

  # INVENTORY: offline.4.5
  light-nix-offline-4-5 =
    assert has "nixos/preload.nix" "[ target.pkgs.haskellPackages.hostname.src ]";
    pass "offline-4-5";

  # INVENTORY: offline.4.6
  light-nix-offline-4-6 =
    assert has "nixos/offline.nix" "flakeInputs ++ config.ojuny.preloadPaths";
    pass "offline-4-6";

  # INVENTORY: offline.4.7
  light-nix-offline-4-7 =
    assert has "nixos/preload.nix" "ojuny.preloadPaths = lib.unique";
    pass "offline-4-7";

  # INVENTORY: offline.5.1
  light-nix-offline-5-1 =
    assert has "nixos/preload.nix" "if builtins.pathExists generated then";
    assert has "nixos/preload.nix" "else";
    pass "offline-5-1";

  # INVENTORY: offline.5.2
  light-nix-offline-5-2 =
    assert has "nixos/preload.nix" ''builtins.filter (path: path != "")'';
    pass "offline-5-2";

  # INVENTORY: offline.5.3
  light-nix-offline-5-3 =
    assert has "nixos/preload.nix" "builtins.appendContext path";
    assert has "nixos/preload.nix" "path = true;";
    pass "offline-5-3";

  # INVENTORY: offline.5.5
  light-nix-offline-5-5 =
    assert has "nixos/preload.nix" "lib.unique";
    pass "offline-5-5";

  # INVENTORY: offline.11.1
  light-nix-offline-11-1 =
    let
      option = (self.nixosConfigurations.ojuny-iso).options.ojuny.prebuildPaths;
    in
    assert option.default == [ ];
    assert lib.hasInfix "list" (option.type.name or "");
    assert lib.hasInfix "Ojuny package store paths" (option.description or "");
    pass "offline-11-1";

  # INVENTORY: offline.11.2
  light-nix-offline-11-2 =
    assert has "nixos/preload.nix"
      "ojuny.prebuildPaths = lib.unique (lib.concatMap outputsOf sourceBuilt);";
    pass "offline-11-2";

  # INVENTORY: offline.11.3
  light-nix-offline-11-3 =
    assert has "nixos/preload.nix" "ojuny.prebuildPaths = lib.unique";
    pass "offline-11-3";

  # INVENTORY: offline.11.4
  light-nix-offline-11-4 =
    assert lib.all (path: has path "isoImage.storeContents = lib.mkAfter config.ojuny.prebuildPaths;") [
      "nixos/iso.nix"
      "nixos/discovery-iso.nix"
      "nixos/unattended.nix"
      "nixos/discovery-unattended.nix"
    ];
    pass "offline-11-4";

  # INVENTORY: persistent.2.1
  light-nix-persistent-2-1 =
    let
      disk = (cfg "ojuny-image-persistent").disko.devices.disk.main;
    in
    assert disk.device == "/dev/vda";
    assert disk.imageSize == "32G";
    assert disk.imageName == "ojuny-persistent";
    pass "persistent-2-1";

  # INVENTORY: persistent.2.2
  light-nix-persistent-2-2 =
    let
      parts = (cfg "ojuny-image-persistent").disko.devices.disk.main.content.partitions;
    in
    assert parts.boot.size == "1M";
    assert parts.boot.type == "EF02";
    assert parts.ESP.size == "4G";
    assert parts.ESP.type == "EF00";
    assert parts.ESP.content.mountpoint == "/boot";
    assert lib.elem "umask=0077" parts.ESP.content.mountOptions;
    assert lib.elem "ojuny-boot" parts.ESP.content.extraArgs;
    assert parts.root.size == "100%";
    pass "persistent-2-2";

  # INVENTORY: persistent.2.3
  light-nix-persistent-2-3 =
    let
      root = (cfg "ojuny-image-persistent").disko.devices.disk.main.content.partitions.root.content;
    in
    assert root.format == "ext4";
    assert root.mountpoint == "/";
    assert lib.elem "ojuny-persist" root.extraArgs;
    pass "persistent-2-3";

  # INVENTORY: persistent.2.4
  light-nix-persistent-2-4 =
    assert lib.all
      (module: lib.elem module (cfg "ojuny-image-persistent").boot.initrd.availableKernelModules)
      [
        "ahci"
        "dm_mod"
        "hid_generic"
        "nvme"
        "sd_mod"
        "sr_mod"
        "usb_storage"
        "usbhid"
        "xhci_pci"
      ];
    pass "persistent-2-4";

  # INVENTORY: persistent.2.6
  light-nix-persistent-2-6 =
    assert has "flake.nix" "disko = {";
    assert has "nixos/persistent.nix" "inputs.disko.nixosModules.disko";
    pass "persistent-2-6";

  # INVENTORY: persistent.3.1
  light-nix-persistent-3-1 =
    let
      root = (cfg "ojuny-image-persistent").fileSystems."/";
    in
    assert root.device == "tmpfs";
    assert root.fsType == "tmpfs";
    assert lib.elem "mode=755" root.options;
    assert lib.elem "size=4G" root.options;
    pass "persistent-3-1";

  # INVENTORY: persistent.3.2
  light-nix-persistent-3-2 =
    let
      persist = (cfg "ojuny-image-persistent").fileSystems."/persist";
    in
    assert persist.fsType == "ext4";
    assert persist.device == "/dev/disk/by-label/ojuny-persist";
    assert persist.neededForBoot == true;
    pass "persistent-3-2";

  # INVENTORY: persistent.3.3
  light-nix-persistent-3-3 =
    let
      store = (cfg "ojuny-image-persistent").fileSystems."/nix/.rw-store";
    in
    assert store.fsType == "tmpfs";
    assert store.neededForBoot == true;
    assert lib.elem "mode=0755" store.options;
    pass "persistent-3-3";

  # INVENTORY: persistent.3.4
  light-nix-persistent-3-4 =
    let
      store = (cfg "ojuny-image-persistent").fileSystems."/nix/store";
    in
    assert store.overlay.lowerdir == [ "/persist/nix/store" ];
    assert store.overlay.upperdir == "/nix/.rw-store/store";
    assert store.overlay.workdir == "/nix/.rw-store/work";
    assert lib.elem "/persist" store.depends;
    assert lib.elem "/nix/.rw-store" store.depends;
    pass "persistent-3-4";

  # INVENTORY: persistent.3.5
  light-nix-persistent-3-5 =
    assert has "nixos/persistent.nix" "hideMounts = true;";
    assert has "nixos/persistent.nix" ''"/home"'';
    assert has "nixos/persistent.nix" ''"/var/lib/nixos"'';
    pass "persistent-3-5";

  # INVENTORY: persistent.4.1
  light-nix-persistent-4-1 =
    let
      loader = (cfg "ojuny-image-persistent").boot.loader;
    in
    assert loader."systemd-boot".enable == false;
    assert loader.grub.enable == true;
    assert loader.grub.efiSupport == true;
    assert loader.grub.efiInstallAsRemovable == true;
    pass "persistent-4-1";

  # INVENTORY: persistent.4.2
  light-nix-persistent-4-2 =
    assert (cfg "ojuny-image-persistent").boot.loader.grub.devices == [ "/dev/vda" ];
    pass "persistent-4-2";

  # INVENTORY: persistent.4.3
  light-nix-persistent-4-3 =
    assert (cfg "ojuny-image-persistent").boot.loader.efi.canTouchEfiVariables == false;
    pass "persistent-4-3";

  # INVENTORY: persistent.5.1
  light-nix-persistent-5-1 =
    assert (cfg "ojuny-image-persistent").networking.hostName == "ojuny";
    assert (cfg "ojuny-image-persistent").system.stateVersion == "26.11";
    pass "persistent-5-1";

  # INVENTORY: persistent.5.2
  light-nix-persistent-5-2 =
    assert (cfg "ojuny-image-persistent").services.displayManager.autoLogin.enable == true;
    assert (cfg "ojuny-image-persistent").services.displayManager.autoLogin.user == "user";
    pass "persistent-5-2";

  # INVENTORY: persistent.5.3
  light-nix-persistent-5-3 =
    assert (cfg "ojuny-image-persistent").ojuny.gpu == "none";
    assert (cfg "ojuny-image-persistent").ojuny.patches == true;
    assert (cfg "ojuny-image-persistent").boot.plymouth.enable == false;
    pass "persistent-5-3";

  # INVENTORY: persistent.5.4
  light-nix-persistent-5-4 =
    assert anyName "disko" (cfg "ojuny-image-persistent").environment.systemPackages;
    assert anyName "git" (cfg "ojuny-image-persistent").environment.systemPackages;
    pass "persistent-5-4";

  # INVENTORY: persistent.5.5
  light-nix-persistent-5-5 =
    assert
      self.nixosConfigurations.ojuny-image-persistent.pkgs.stdenv.hostPlatform.system == "x86_64-linux";
    pass "persistent-5-5";

  light-nix-aarch64-configs =
    let
      aarch64Names = [
        "ojuny-iso"
        "ojuny-iso-discovery"
        "ojuny-unattended"
        "ojuny-unattended-discovery"
        "ojuny-iso-offline"
        "ojuny-unattended-offline"
      ];
      x86BaseNames = {
        ojuny-iso = "ojuny-installer";
        ojuny-iso-discovery = "ojuny-discovery";
        ojuny-unattended = "ojuny-unattended";
        ojuny-unattended-discovery = "ojuny-unattended-discovery";
        ojuny-iso-offline = "ojuny-offline";
        ojuny-unattended-offline = "ojuny-unattended-offline";
      };
      cfgAarch64 = name: self.nixosConfigurations."${name}-aarch64".config;
      aarch64Packages = name: self.nixosConfigurations."${name}-aarch64".pkgs;
      isDerivation = p: builtins.isAttrs p && ((p.type or null) == "derivation");
      allAarch64Drvs =
        items: lib.all (p: (p.system or null) == "aarch64-linux") (builtins.filter isDerivation items);
      unattendedDisk = (cfgAarch64 "ojuny-unattended").environment.etc."ojuny/disk-config.nix".text;
      offlineContents = (cfgAarch64 "ojuny-iso-offline").isoImage.storeContents;
      unattendedOfflineContents = (cfgAarch64 "ojuny-unattended-offline").isoImage.storeContents;
    in
    assert lib.all (
      name:
      let
        config = cfgAarch64 name;
      in
      (aarch64Packages name).stdenv.hostPlatform.system == "aarch64-linux"
      && config.isoImage.makeEfiBootable
      && !config.isoImage.makeBiosBootable
      && lib.hasInfix "-aarch64" config.image.baseName
      && lib.hasInfix "-aarch64" config.image.fileName
    ) aarch64Names;
    assert lib.all (
      name:
      let
        config = self.nixosConfigurations.${name}.config;
      in
      (self.nixosConfigurations.${name}.pkgs.stdenv.hostPlatform.system == "x86_64-linux")
      && config.image.baseName == x86BaseNames.${name}
    ) (builtins.attrNames x86BaseNames);
    assert lib.hasInfix "EF00" unattendedDisk;
    assert !(lib.hasInfix "EF02" unattendedDisk);
    assert !(anyName "microcode" offlineContents);
    assert !(anyName "microcode" unattendedOfflineContents);
    assert !(anyName "grub" unattendedOfflineContents);
    assert lib.all (name: allAarch64Drvs (cfgAarch64 name).isoImage.storeContents) aarch64Names;
    pass "aarch64-configs";

  light-nix-aarch64-packages =
    let
      pairs = {
        ojuny-iso = "ojuny-iso-aarch64";
        ojuny-iso-discovery = "ojuny-iso-discovery-aarch64";
        unattended-iso = "ojuny-unattended-aarch64";
        unattended-iso-discovery = "ojuny-unattended-discovery-aarch64";
        ojuny-iso-offline = "ojuny-iso-offline-aarch64";
        unattended-iso-offline = "ojuny-unattended-offline-aarch64";
      };
      x86Pairs = {
        ojuny-iso = "ojuny-iso";
        ojuny-iso-discovery = "ojuny-iso-discovery";
        unattended-iso = "ojuny-unattended";
        unattended-iso-discovery = "ojuny-unattended-discovery";
        ojuny-iso-offline = "ojuny-iso-offline";
        unattended-iso-offline = "ojuny-unattended-offline";
      };
    in
    assert lib.all (
      package:
      self.packages.aarch64-linux.${package}
      == self.nixosConfigurations.${pairs.${package}}.config.system.build.isoImage
    ) (builtins.attrNames pairs);
    assert lib.all (
      package:
      self.packages.x86_64-linux.${package}
      == self.nixosConfigurations.${x86Pairs.${package}}.config.system.build.isoImage
    ) (builtins.attrNames x86Pairs);
    assert !(builtins.hasAttr "ojuny-image-persistent" self.packages.aarch64-linux);
    assert
      self.packages.aarch64-linux.ojuny-iso.outPath != self.packages.x86_64-linux.ojuny-iso.outPath;
    assert lib.all (p: (p.system or null) == "aarch64-linux") (
      builtins.attrValues self.packages.aarch64-linux
    );
    pass "aarch64-packages";

  light-nix-aarch64-template =
    let
      template = inputs.ojuny-template;
      isDerivation = p: builtins.isAttrs p && ((p.type or null) == "derivation");
      allAarch64 =
        items: lib.all (p: (p.system or null) == "aarch64-linux") (builtins.filter isDerivation items);
    in
    assert allAarch64 (builtins.attrValues template.packages.aarch64-linux);
    assert allAarch64 template.nixosConfigurations.ojuny-aarch64.config.environment.systemPackages;
    pass "aarch64-template";

  light-nix-aarch64-hardware =
    assert has "flake.nix" "\"aarch64-linux\"";
    assert has "flake.nix" "configsBySystem = lib.genAttrs systems mkConfigs;";
    assert has "flake.nix" "ojuny-iso-aarch64 = configsBySystem.aarch64-linux.iso;";
    assert has "nixos/unattended-install.py" "nixpkgs.hostPlatform = lib.mkDefault {host_platform};";
    assert has "nixos/unattended-install.py" "host_platform=nix_string(system)";
    assert has "nixos/unattended-install.py" ''install_system() != "x86_64-linux"'';
    assert has "nixos/unattended-install.py" "BIOS firmware is only supported on x86_64-linux";
    assert has "nixos/unattended-common.nix"
      ''settings.firmware != "bios" || pkgs.stdenv.hostPlatform.isx86'';
    assert has "nixos/unattended-common.nix"
      "unattended.firmware = bios is only supported on x86_64-linux";
    assert !(has "nixos/flake_structure.py" ''system = "x86_64-linux"'');
    assert
      !(has "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py" ''system = "x86_64-linux"'');
    assert has "packages/ojuny-calamares-extensions/modules/ojuny/main.py" "def normalized_firmware";
    assert has "packages/ojuny-calamares-extensions/modules/ojuny/main.py"
      "BIOS firmware is not supported on";
    assert has "packages/ojuny-calamares-extensions/branding/ojuny/notes-summary.qml"
      ''Global.value("firmwareType") !== "bios"'';
    assert has "scripts/make-unattended-iso.sh" "--system SYSTEM";
    assert has "scripts/make-unattended-iso.sh" "packages.$target_system.$iso_output";
    assert has "scripts/make-unattended-iso.sh" "firmware bios is only supported on x86_64-linux";
    assert has "scripts/offline-preload-frontier.sh" "TARGET_SYSTEM";
    assert has "scripts/offline-preload-frontier.sh" "iso_config=\"ojuny-iso-offline-aarch64\"";
    assert has "nixos/preload.nix" "preload-paths-\${hostSystem}.txt";
    pass "aarch64-hardware";
}
