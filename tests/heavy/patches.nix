{
  pkgs,
  self,
  inputs,
}:
let
  lib = pkgs.lib;
  system = pkgs.stdenv.hostPlatform.system;

  diskoPkgs = inputs.disko.inputs.nixpkgs.legacyPackages.${system};

  diskoScript =
    disk: text:
    let
      config = pkgs.writeText "ojuny-disk-config.nix" (
        lib.replaceStrings [ "@OJUNY_DISK@" ] [ disk ] text
      );
    in
    import (inputs.disko.outPath + "/cli.nix") {
      pkgs = diskoPkgs;
      mode = "destroy,format,mount";
      diskoFile = config;
      rootMountPoint = "/mnt";
    };

  diskNames = [
    "/dev/vdb"
    "/dev/vdc"
    "/dev/vdd"
  ];

  diskoScriptsFor =
    preseeds: disks:
    lib.concatMap (text: map (disk: diskoScript disk text) (lib.take (lib.length disks) diskNames)) (
      lib.attrValues preseeds
    );

  baseSettings = import ../../unattended/default-settings.nix;

  settings = baseSettings // {
    disk = "/dev/vdb";
    firmware = "efi";
    confirmSeconds = 0;
    finalAction = "poweroff";
  };

  encryptedSettings = settings // {
    encryption = {
      enable = true;
      passphrase = "test-passphrase";
    };
  };

  bootPartition = {
    size = "1M";
    priority = 1;
    type = "EF02";
  };

  windowsPartition = {
    size = "10G";
    priority = 1;
  };

  espPartition =
    {
      size ? "4G",
      label ? "OJUNY",
      priority ? 2,
    }:
    {
      inherit size priority;
      type = "EF00";
      content = {
        type = "filesystem";
        format = "vfat";
        extraArgs = lib.optionals (label != null) [
          "-n"
          label
        ];
        mountpoint = "/boot";
        mountOptions = [ "umask=0077" ];
      };
    };

  rootPartition =
    {
      size ? "100%",
      priority ? 4,
      encrypted ? false,
      passwordFile ? "/etc/ojuny/luks.key",
    }:
    {
      inherit size priority;
      content =
        if encrypted then
          {
            type = "luks";
            name = "cryptroot";
            settings.allowDiscards = true;
            inherit passwordFile;
            content = {
              type = "filesystem";
              format = "ext4";
              mountpoint = "/";
            };
          }
        else
          {
            type = "filesystem";
            format = "ext4";
            mountpoint = "/";
          };
    };

  swapPartition =
    {
      size ? "4G",
      priority ? 3,
      label ? null,
      encrypted ? false,
      passwordFile ? "/etc/ojuny/luks.key",
    }:
    {
      inherit size priority;
      content =
        if encrypted then
          {
            type = "luks";
            name = "cryptswap";
            settings.allowDiscards = true;
            inherit passwordFile;
            content = {
              type = "swap";
              extraArgs = lib.optionals (label != null) [
                "-L"
                label
              ];
            };
          }
        else
          {
            type = "swap";
            extraArgs = lib.optionals (label != null) [
              "-L"
              label
            ];
          };
    };

  mkLayout = partitions: {
    disko.devices.disk.main = {
      device = "@OJUNY_DISK@";
      type = "disk";
      content = {
        type = "gpt";
        inherit partitions;
      };
    };
  };

  preseed = partitions: lib.generators.toPretty { } (mkLayout partitions);

  installerModule =
    {
      testSettings,
      preseeds,
      disks,
      diskOptions ? { },
    }:
    {
      _module.args.inputs = inputs;
      _module.args.settings = testSettings;
      imports = [ ../../nixos/unattended-common.nix ];

      system.stateVersion = "26.11";
      nix.nixPath = lib.mkForce [ "nixpkgs=${diskoPkgs.path}" ];

      users.groups.nixos = { };
      users.users.nixos = lib.mkForce {
        isNormalUser = true;
        group = "nixos";
        uid = 1000;
      };

      environment.etc =
        lib.mapAttrs' (
          name: text: lib.nameValuePair "ojuny/preseeds/${name}.nix" { inherit text; }
        ) preseeds
        // {
          "ojuny/partition-only.py".source = ../partition/partition-only.py;
          "ojuny/luks-sector-size.py".source = ../partition/luks-sector-size.py;
        };

      systemd.services.ojuny-unattended-install.wantedBy = lib.mkForce [ ];

      virtualisation = {
        memorySize = 2048;
        emptyDiskImages = map (size: { inherit size; } // diskOptions) disks;
        additionalPaths = diskoScriptsFor preseeds disks;
      };
    };

  mkTest =
    {
      name,
      testSettings ? settings,
      preseeds,
      disks ? [ 20480 ],
      diskOptions ? { },
      script,
    }:
    pkgs.testers.nixosTest {
      inherit name;
      nodes.machine = installerModule {
        testSettings = testSettings;
        inherit preseeds disks diskOptions;
      };
      testScript = ''
        import json

        machine.wait_for_unit("multi-user.target")

        def apply(disk, preseed, mode="destroy,format,mount"):
            machine.succeed(
                "python3 /etc/ojuny/partition-only.py "
                + disk
                + " /etc/ojuny/preseeds/"
                + preseed
                + ".nix "
                + mode
            )

        def parts(disk):
            report = json.loads(
                machine.succeed(
                    "lsblk -J -b -o NAME,PATH,SIZE,TYPE,FSTYPE,LABEL,PARTTYPENAME,MOUNTPOINTS "
                    + disk
                )
            )
            return report["blockdevices"][0].get("children") or []

        def by_type(disk, parttype):
            return [part for part in parts(disk) if part.get("parttypename") == parttype]

        def by_fstype(disk, fstype):
            return [part for part in parts(disk) if part.get("fstype") == fstype]

        def starts(disk):
            report = json.loads(machine.succeed("sfdisk -J " + disk))
            return report["partitiontable"]["partitions"]

        patch = ${builtins.toJSON patch}
        kpmcorePatch = ${builtins.toJSON kpmcorePatch}
      ''
      + script;
    };

  patch = builtins.readFile ../../packages/calamares-ojuny-esp.patch;
  kpmcorePatch = builtins.readFile ../../packages/kpmcore-luks2-sector-size.patch;
in
{
  # INVENTORY: patches.1.5
  heavy-patches-1-5 = mkTest {
    name = "patches-1-5-swap-choices";
    preseeds = {
      swap-small = preseed {
        boot = bootPartition;
        ESP = espPartition { };
        swap = swapPartition { size = "4G"; };
        root = rootPartition { };
      };
      swap-suspend = preseed {
        boot = bootPartition;
        ESP = espPartition { };
        swap = swapPartition { size = "8G"; };
        root = rootPartition { };
      };
      swap-none = preseed {
        boot = bootPartition;
        ESP = espPartition { };
        root = rootPartition { };
      };
    };
    disks = [
      20480
      20480
      20480
    ];
    script = ''
      assert "SmallSwap" in patch and "FullSwap" in patch and "NoSwap" in patch

      apply("/dev/vdb", "swap-small")
      assert by_fstype("/dev/vdb", "swap"), parts("/dev/vdb")

      apply("/dev/vdc", "swap-suspend")
      assert by_fstype("/dev/vdc", "swap"), parts("/dev/vdc")

      apply("/dev/vdd", "swap-none")
      assert not by_fstype("/dev/vdd", "swap"), parts("/dev/vdd")
    '';
  };

  # INVENTORY: patches.1.6
  heavy-patches-1-6 = mkTest {
    name = "patches-1-6-swap-free-space-threshold";
    preseeds.swap-threshold = preseed {
      boot = bootPartition;
      ESP = espPartition { };
      root = rootPartition { };
    };
    disks = [ 10240 ];
    script = ''
      assert "availableSpaceB <= requiredSpaceB + 600_MiB + suggestedSwapSizeB" in patch

      apply("/dev/vdb", "swap-threshold")
      assert not by_fstype("/dev/vdb", "swap"), parts("/dev/vdb")
      assert by_fstype("/dev/vdb", "ext4"), parts("/dev/vdb")
    '';
  };

  # INVENTORY: patches.1.7
  heavy-patches-1-7 = mkTest {
    name = "patches-1-7-swap-encryption";
    testSettings = encryptedSettings;
    preseeds = {
      swap-encrypted = preseed {
        boot = bootPartition;
        ESP = espPartition { };
        swap = swapPartition {
          encrypted = true;
          label = "OJUNYSWAP";
        };
        root = rootPartition { encrypted = true; };
      };
      swap-plain = preseed {
        boot = bootPartition;
        ESP = espPartition { };
        swap = swapPartition { label = "OJUNYSWAP"; };
        root = rootPartition { };
      };
    };
    disks = [
      20480
      20480
    ];
    script = ''
      assert "createNewEncryptedPartition" in patch
      assert "luksPassphrase.isEmpty()" in patch

      apply("/dev/vdb", "swap-encrypted")
      encrypted_swap = by_fstype("/dev/vdb", "crypto_LUKS")
      assert encrypted_swap, parts("/dev/vdb")
      machine.succeed("cryptsetup luksDump " + encrypted_swap[0]["path"])

      apply("/dev/vdc", "swap-plain")
      plain_swap = by_fstype("/dev/vdc", "swap")
      assert plain_swap, parts("/dev/vdc")
      machine.fail("cryptsetup luksDump " + plain_swap[0]["path"])
    '';
  };

  # INVENTORY: patches.1.8
  heavy-patches-1-8 = mkTest {
    name = "patches-1-8-swap-label";
    preseeds.swap-label = preseed {
      boot = bootPartition;
      ESP = espPartition { };
      swap = swapPartition { label = "OJUNYSWAP"; };
      root = rootPartition { };
    };
    script = ''
      assert "swapPartitionName" in patch
      assert "setLabel" in patch

      apply("/dev/vdb", "swap-label")
      swap = by_fstype("/dev/vdb", "swap")
      assert swap, parts("/dev/vdb")
      assert swap[0]["label"] == "OJUNYSWAP", swap
    '';
  };

  # INVENTORY: patches.2.1
  heavy-patches-2-1 = mkTest {
    name = "patches-2-1-alongside-esp";
    preseeds.alongside = preseed {
      windows = windowsPartition;
      ESP = espPartition { priority = 2; };
      root = rootPartition { priority = 3; };
    };
    script = ''
      apply("/dev/vdb", "alongside")

      esp = by_type("/dev/vdb", "EFI System")
      assert len(esp) == 1, parts("/dev/vdb")
      assert int(esp[0]["size"]) >= 4 * 1024**3, esp
      root = by_fstype("/dev/vdb", "ext4")
      assert root, parts("/dev/vdb")
    '';
  };

  # INVENTORY: patches.2.2
  heavy-patches-2-2 = mkTest {
    name = "patches-2-2-replace-esp";
    preseeds.replace = preseed {
      ESP = espPartition { priority = 1; };
      root = rootPartition { priority = 2; };
    };
    script = ''
      apply("/dev/vdb", "replace")

      esp = by_type("/dev/vdb", "EFI System")
      root = by_fstype("/dev/vdb", "ext4")
      assert len(esp) == 1, parts("/dev/vdb")
      assert root, parts("/dev/vdb")
      table = starts("/dev/vdb")
      assert table[0]["type"] == "EF00", table
      assert table[0]["start"] < table[1]["start"], table
    '';
  };

  # INVENTORY: patches.2.3
  heavy-patches-2-3 = mkTest {
    name = "patches-2-3-esp-attributes";
    preseeds.esp = preseed {
      boot = bootPartition;
      ESP = espPartition { };
      root = rootPartition { };
    };
    script = ''
      assert "FileSystem::Fat32" in patch
      assert 'QStringLiteral( "OJUNY" )' in patch
      assert "KPM_PARTITION_FLAG_ESP" in patch

      apply("/dev/vdb", "esp")
      esp = by_type("/dev/vdb", "EFI System")
      assert len(esp) == 1, parts("/dev/vdb")
      assert esp[0]["fstype"] == "vfat", esp
      assert esp[0]["label"] == "OJUNY", esp
      assert "/boot" in (esp[0].get("mountpoints") or []), esp
    '';
  };

  # INVENTORY: patches.2.4
  heavy-patches-2-4 = mkTest {
    name = "patches-2-4-existing-esp";
    preseeds.existing-esp = preseed {
      boot = bootPartition;
      ESP = espPartition { };
      root = rootPartition { };
    };
    script = ''
      assert "hasDedicatedEsp" in patch

      apply("/dev/vdb", "existing-esp")
      esp = by_type("/dev/vdb", "EFI System")
      assert len(esp) == 1, parts("/dev/vdb")
    '';
  };

  # INVENTORY: patches.2.5
  heavy-patches-2-5 = mkTest {
    name = "patches-2-5-esp-does-not-fit";
    preseeds.no-esp = preseed {
      boot = bootPartition;
      root = rootPartition { priority = 2; };
    };
    disks = [ 10240 ];
    script = ''
      assert "espLastSector < oldLastSector" in patch

      apply("/dev/vdb", "no-esp")
      assert not by_type("/dev/vdb", "EFI System"), parts("/dev/vdb")
      assert by_fstype("/dev/vdb", "ext4"), parts("/dev/vdb")
    '';
  };

  # INVENTORY: patches.2.6
  heavy-patches-2-6 = mkTest {
    name = "patches-2-6-root-after-esp";
    preseeds.root-after-esp = preseed {
      boot = bootPartition;
      ESP = espPartition { priority = 1; };
      root = rootPartition { priority = 2; };
    };
    script = ''
      assert "rootFirstSector = espLastSector + 1" in patch

      apply("/dev/vdb", "root-after-esp")
      table = starts("/dev/vdb")
      assert table[0]["type"] == "EF00", table
      assert table[1]["start"] > table[0]["start"], table
      assert table[1]["start"] >= table[0]["start"] + table[0]["size"], table
    '';
  };

  # INVENTORY: patches.2.7
  heavy-patches-2-7 = mkTest {
    name = "patches-2-7-esp-selector-order";
    preseeds.selector = preseed {
      boot = bootPartition;
      ESP = espPartition { priority = 1; };
      root = rootPartition { priority = 2; };
    };
    script = ''
      layout = patch.index("m_core->layoutApply( dev,")
      selector = patch.index("setupEfiSystemPartitionSelector();", layout)
      assert selector > layout

      apply("/dev/vdb", "selector")
      table = starts("/dev/vdb")
      assert table[0]["type"] == "EF00", table
      assert table[1]["start"] > table[0]["start"], table
    '';
  };

  # INVENTORY: patches.6.6
  heavy-patches-6-6 = mkTest {
    name = "patches-6-6-luks-sector-size";
    testSettings = encryptedSettings;
    diskOptions = {
      driveConfig.deviceExtraOpts = {
        logical_block_size = "4096";
        physical_block_size = "4096";
      };
    };
    preseeds.sector-size = preseed {
      boot = bootPartition;
      ESP = espPartition { };
      swap = swapPartition { };
      root = rootPartition { };
    };
    disks = [ 10240 ];
    script = ''
      assert "BLKSSZGET" in kpmcorePatch
      assert "--sector-size" in kpmcorePatch

      assert machine.succeed("blockdev --getss /dev/vdb").strip() == "4096"

      apply("/dev/vdb", "sector-size")
      swap = by_fstype("/dev/vdb", "swap")
      assert swap, parts("/dev/vdb")
      machine.succeed("python3 /etc/ojuny/luks-sector-size.py " + swap[0]["path"])
      dump = machine.succeed("cryptsetup luksDump " + swap[0]["path"])
      assert "Sector size: 4096" in dump, dump
    '';
  };
}
