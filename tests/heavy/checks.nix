{
  pkgs,
  self,
  inputs,
}:
let
  lib = pkgs.lib;
  system = pkgs.stdenv.hostPlatform.system;
  suffix = lib.optionalString (system != "x86_64-linux") "-aarch64";
  cfg = name: self.nixosConfigurations.${name + suffix}.config;
  pkg = name: self.packages.${system}.${name};

  acceptance = import ../acceptance.nix {
    inherit pkgs;
    template = inputs.ojuny-template;
  };

  installVm = import ../install-vm.nix {
    inherit pkgs;
    iso = "${(cfg "ojuny-unattended-offline").system.build.isoImage}/iso/${(cfg "ojuny-unattended-offline").image.fileName}";
  };

  persistent16 = self.nixosConfigurations.ojuny-image-persistent.extendModules {
    modules = [
      {
        disko.devices.disk.main.imageSize = lib.mkForce "16G";
      }
    ];
  };

  pass = name: pkgs.runCommand name { } "touch $out";
in
{
  # INVENTORY: flake.3.2
  heavy-flake-3-2 =
    pkgs.runCommand "heavy-flake-3-2"
      {
        nativeBuildInputs = [
          pkgs.coreutils
          pkgs.util-linux
          pkgs.gnugrep
        ];
      }
      ''
        iso=$(echo ${pkg "ojuny-iso"}/iso/*.iso)
        test -f "$iso"
        blkid -p "$iso" > blkid.txt
        grep -q 'OJUNY_INSTALLER' blkid.txt
        touch $out
      '';

  # INVENTORY: offline.3.4
  heavy-offline-3-4 =
    pkgs.runCommand "heavy-offline-3-4"
      {
        nativeBuildInputs = [
          pkgs.coreutils
          pkgs.gnugrep
          pkgs.squashfsTools
          pkgs.xorriso
        ];
        inherit ((cfg "ojuny-iso-offline").environment.etc."ojuny/flake-inputs") text;
        passAsFile = [ "text" ];
      }
      ''
        iso=$(echo ${pkg "ojuny-iso-offline"}/iso/*.iso)
        test -f "$iso"
        xorriso -osirrox on -indev "$iso" -extract /nix-store.squashfs nix-store.squashfs >/dev/null 2>&1
        unsquashfs -l nix-store.squashfs > listing.txt
        if grep -q '^squashfs-root/' listing.txt; then
          sed -i 's|^squashfs-root/||' listing.txt
        fi
        while IFS= read -r path; do
          test -z "$path" && continue
          grep -qx "''${path#/}" listing.txt || {
            echo "offline ISO store is missing $path"
            exit 1
          }
        done < "$textPath"
        touch $out
      '';

  # INVENTORY: checks.11.1
  offline-iso-size =
    pkgs.runCommand "check-offline-iso-size"
      {
        nativeBuildInputs = [ pkgs.coreutils ];
      }
      ''
        size=$(stat -c %s ${(cfg "ojuny-iso-offline").system.build.isoImage}/iso/*.iso)
        echo "offline attended ISO: $size bytes"
        test "$size" -le 8000000000 || { echo "offline attended ISO exceeds 8 GB"; exit 1; }
        test "$size" -le 7400000000 || echo "warning: offline attended ISO exceeds 7.4 GB"
        touch $out
      '';

  # INVENTORY: checks.12.1
  offline-unattended-iso-size =
    pkgs.runCommand "check-offline-unattended-iso-size"
      {
        nativeBuildInputs = [ pkgs.coreutils ];
      }
      ''
        size=$(stat -c %s ${(cfg "ojuny-unattended-offline").system.build.isoImage}/iso/*.iso)
        echo "offline unattended ISO: $size bytes"
        test "$size" -le 8000000000 || { echo "offline unattended ISO exceeds 8 GB"; exit 1; }
        test "$size" -le 7400000000 || echo "warning: offline unattended ISO exceeds 7.4 GB"
        touch $out
      '';

  # INVENTORY: tests.2.1
  heavy-tests-2-1 = acceptance.session;

  # INVENTORY: tests.2.2
  heavy-tests-2-2 =
    assert lib.length acceptance.stability == 5;
    assert lib.all (
      index:
      lib.any (
        derivation: lib.hasInfix "acceptance-session-${toString index}" derivation.name
      ) acceptance.stability
    ) (lib.range 1 5);
    pass "heavy-tests-2-2";

  # INVENTORY: tests.2.3
  heavy-tests-2-3 =
    pkgs.runCommand "heavy-tests-2-3"
      {
        nativeBuildInputs = [ pkgs.gnugrep ];
      }
      ''
        grep -Fq 'imports = [ template.modules.nixos.host-imports ];' ${../acceptance.nix}
        grep -Fq 'virtualisation.graphics = true;' ${../acceptance.nix}
        grep -Fq -- '-device' ${../acceptance.nix}
        grep -Fq 'virtio-vga-gl' ${../acceptance.nix}
        touch $out
      '';

  # INVENTORY: tests.2.4
  heavy-tests-2-4 =
    pkgs.runCommand "heavy-tests-2-4"
      {
        nativeBuildInputs = [ pkgs.gnugrep ];
      }
      ''
        grep -Fq 'pkgs.tesseract' ${../acceptance.nix}
        grep -Fq 'enableOCR = true;' ${../acceptance.nix}
        touch $out
      '';

  # INVENTORY: persistent.2.5
  heavy-persistent-2-5 =
    pkgs.runCommand "heavy-persistent-2-5"
      {
        nativeBuildInputs = [ pkgs.coreutils ];
      }
      ''
        export HOME=$TMPDIR
        image_script=${persistent16.config.system.build.diskoImagesScript}
        if [ -d "$image_script" ]; then
          image_script="$image_script/bin/ojuny-disko-images"
        fi
        "$image_script"
        size=$(stat -c %s "$PWD/ojuny-persistent.raw")
        test "$size" -ge 16000000000
        test "$size" -le 17500000000
        touch $out
      '';

  # INVENTORY: tests.3.5
  heavy-tests-3-5 =
    pkgs.runCommand "heavy-tests-3-5"
      {
        nativeBuildInputs = [
          pkgs.coreutils
          pkgs.qemu
        ];
      }
      ''
        export HOME=$TMPDIR
        ${installVm}/bin/acceptance-install
        touch $out
      '';

  # INVENTORY: iso.8.3
  heavy-iso-8-3 = pkgs.vmTools.runInLinuxVM (
    pkgs.runCommand "heavy-iso-8-3"
      {
        nativeBuildInputs = [
          pkgs.coreutils
          pkgs.python3
          pkgs.util-linux
        ];
        prompt = "${(cfg "ojuny-iso").systemd.services.ojuny-live-media-eject.serviceConfig.ExecStart}";
      }
      ''
        python3 ${./eject-prompt.py} "$prompt"
        touch $out
      ''
  );
}
// import ./persistent.nix {
  inherit pkgs self inputs;
}
// import ./reproducibility.nix {
  inherit pkgs self inputs;
}
// import ./patches.nix {
  inherit pkgs self inputs;
}
