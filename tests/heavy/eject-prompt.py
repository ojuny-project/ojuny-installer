"""Drive the live-media-eject prompt through a pty bound to /dev/console."""

import os
import pty
import select
import subprocess
import sys
import time

PROMPT = b"Please remove the installation medium, then press ENTER."


def main():
    script = sys.argv[1]
    master, slave = pty.openpty()
    slave_name = os.ttyname(slave)
    subprocess.run(["mount", "--bind", slave_name, "/dev/console"], check=True)

    process = subprocess.Popen(
        [script],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        close_fds=True,
    )
    os.close(slave)

    output = b""
    deadline = time.time() + 15
    while time.time() < deadline:
        ready, _, _ = select.select([master], [], [], 0.5)
        if not ready:
            continue
        chunk = os.read(master, 4096)
        if not chunk:
            break
        output += chunk
        if PROMPT in output:
            break

    assert PROMPT in output, "prompt text missing: {!r}".format(output)
    time.sleep(0.5)
    assert process.poll() is None, "prompt exited before Enter was pressed"

    os.write(master, b"\n")
    status = process.wait(timeout=15)
    assert status == 0, "prompt exited with status {}".format(status)


if __name__ == "__main__":
    main()
