{
  pkgs,
  self,
  inputs,
}:
let
  lib = pkgs.lib;

  persistent = self.nixosConfigurations.ojuny-image-persistent;

  # The shipped image has no test driver backdoor and no serial console login.
  # This variant keeps every product module and adds only the test
  # instrumentation, so the assertions run against the real runtime layout.
  testImage = persistent.extendModules {
    modules = [
      (
        { lib, modulesPath, ... }:
        {
          imports = [
            (modulesPath + "/testing/test-instrumentation.nix")
            (modulesPath + "/profiles/qemu-guest.nix")
          ];
          environment.systemPackages = [
            pkgs.efibootmgr
            pkgs.hello
          ];
          networking.usePredictableInterfaceNames = lib.mkForce false;
          nixpkgs.config = lib.mkForce { };
        }
      )
    ];
  };

  rawImage =
    pkgs.runCommand "ojuny-persistent-test-image"
      {
        nativeBuildInputs = [
          pkgs.coreutils
          pkgs.qemu
          pkgs.util-linux
        ];
      }
      ''
        export HOME=$TMPDIR
        ${testImage.config.system.build.diskoImagesScript}
        test -f ojuny-persistent.raw
        mv ojuny-persistent.raw $out
      '';

  bootPrelude = ''
    import json
    import shutil
    import subprocess

    disk = "/tmp/ojuny-persistent-test.qcow2"
    subprocess.run(
        [
            "${pkgs.qemu}/bin/qemu-img",
            "create",
            "-f",
            "qcow2",
            "-b",
            "${rawImage}",
            "-F",
            "raw",
            disk,
        ],
        check=True,
    )

    def boot(name, uefi=False, efivars=None):
        args = [
            "${pkgs.qemu_test}/bin/qemu-system-x86_64",
            "-machine",
            "accel=kvm:tcg",
            "-m",
            "2048",
            "-smp",
            "2",
            "-drive",
            "file=" + disk + ",format=qcow2,if=virtio",
        ]
        if uefi:
            args += [
                "-drive",
                "if=pflash,format=raw,unit=0,readonly=on,file=${pkgs.OVMF.firmware}",
            ]
            if efivars is not None:
                args += [
                    "-drive",
                    "if=pflash,format=raw,unit=1,file=" + efivars,
                ]
        machine = create_machine(start_command=" ".join(args), name=name)
        machine.start()
        machine.wait_for_unit("multi-user.target")
        return machine

    def partitions(machine):
        report = json.loads(
            machine.succeed(
                "lsblk -J -b -o NAME,PATH,TYPE,FSTYPE,LABEL,PARTTYPENAME,MOUNTPOINTS /dev/vda"
            )
        )
        return report["blockdevices"][0].get("children") or []
  '';

  mkTest =
    name: script:
    pkgs.testers.nixosTest {
      inherit name;
      nodes.machine = { };
      testScript = bootPrelude + script;
    };
in
{
  # INVENTORY: persistent.3.6
  heavy-persistent-3-6 = mkTest "persistent-runtime-package-transient" ''
    machine = boot("persistent-package-1")
    machine.succeed("nix profile install --profile /nix/var/nix/profiles/default ${pkgs.hello}")
    machine.succeed("nix profile list --profile /nix/var/nix/profiles/default | grep -q hello")
    machine.succeed("sync")
    machine.shutdown()

    machine = boot("persistent-package-2")
    machine.succeed("test ! -e /nix/var/nix/profiles/default")
    machine.succeed("test ! -e /nix/var/nix/profiles/default/bin/hello")
  '';

  # INVENTORY: persistent.3.7
  heavy-persistent-3-7 = mkTest "persistent-home-survives-reboot" ''
    machine = boot("persistent-home-1")
    machine.succeed("mkdir -p /home/user")
    machine.succeed("printf '%s\\n' probe > /home/user/probe.txt")
    machine.succeed("sync")
    machine.shutdown()

    machine = boot("persistent-home-2")
    machine.succeed("test \"$(cat /home/user/probe.txt)\" = probe")
    machine.succeed("test -d /persist/home")
  '';

  # INVENTORY: persistent.4.4
  heavy-persistent-4-4 = mkTest "persistent-uefi-grub-boot" ''
    machine = boot("persistent-uefi-grub", uefi=True)
    machine.succeed("test -d /sys/firmware/efi")
    machine.succeed("test -f /boot/grub/grub.cfg")
    machine.succeed("test -f /boot/EFI/BOOT/BOOTX64.EFI")
    machine.succeed("test -d /boot/grub/x86_64-efi")
    machine.succeed("id user")
    machine.succeed("mountpoint -q /persist")
  '';

  # INVENTORY: persistent.4.5
  heavy-persistent-4-5 = mkTest "persistent-no-nvram-boot-entry" ''
    efivars = "/tmp/ojuny-persistent-efivars.fd"
    shutil.copyfile("${pkgs.OVMF.variables}", efivars)

    machine = boot("persistent-efivars", uefi=True, efivars=efivars)
    machine.succeed("test -d /sys/firmware/efi/efivars")
    entries = machine.succeed("efibootmgr -v")
    assert "ojuny" not in entries.lower(), entries
    assert "Linux Boot Manager" not in entries, entries
  '';

  # INVENTORY: persistent.4.6
  heavy-persistent-4-6 = mkTest "persistent-bios-grub-boot" ''
    machine = boot("persistent-bios-grub")
    machine.fail("test -d /sys/firmware/efi")
    machine.succeed("test -f /boot/grub/grub.cfg")
    machine.succeed("test -d /boot/grub/i386-pc")
    machine.succeed("id user")
    machine.succeed("mountpoint -q /persist")
  '';
}
