{
  pkgs,
  iso,
  memory ? 4096,
  cpus ? 2,
}:

let
  system = pkgs.stdenv.hostPlatform.system;
  qemu =
    if system == "aarch64-linux" then
      "${pkgs.qemu}/bin/qemu-system-aarch64"
    else
      "${pkgs.qemu}/bin/qemu-system-x86_64";
in
pkgs.writeShellApplication {
  name = "acceptance-install";
  runtimeInputs = [
    pkgs.qemu
    pkgs.coreutils
  ];
  text = ''
    work=$(mktemp -d)
    qemu-img create -f qcow2 "$work/disk.qcow2" 20G
    args=(
      -m ${toString memory}
      -smp ${toString cpus}
      -drive "file=$work/disk.qcow2,if=virtio,format=qcow2"
      -cdrom ${iso}
      -nic none
      -no-reboot
      -display none
      -serial null
    )
    if [ "${system}" = "aarch64-linux" ]; then
      cp ${pkgs.OVMF.variables} "$work/efivars.fd"
      chmod u+w "$work/efivars.fd"
      args+=(
        -machine virt
        -cpu max
        -drive "if=pflash,format=raw,unit=0,readonly=on,file=${pkgs.OVMF.firmware}"
        -drive "if=pflash,format=raw,unit=1,file=$work/efivars.fd"
      )
    else
      args+=(-boot order=d)
    fi
    timeout 3600 ${qemu} "''${args[@]}"
    test -s "$work/disk.qcow2"
  '';
}
