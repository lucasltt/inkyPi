from __future__ import annotations

import argparse
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path


try:
    import paramiko
except ModuleNotFoundError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "paramiko==3.5.0"])
    import paramiko


ROOT = Path(__file__).resolve().parent.parent
REMOTE_DIR = "/opt/inky-dashboard"
SERVICE_NAME = "inky-dashboard.service"
WAVESHARE_RAW = "https://raw.githubusercontent.com/waveshareteam/e-Paper/master/RaspberryPi_JetsonNano/python/lib/waveshare_epd"
WAVESHARE_FILES = ("epd7in5_V2.py", "epdconfig.py")


@dataclass(frozen=True)
class Connection:
    host: str
    user: str
    password: str


def parse_connect(path: Path) -> Connection:
    text = path.read_text(encoding="utf-8")
    host_match = re.search(r"ssh\s+([^\s]+)", text)
    user_match = re.search(r"user\s+([^\s]+)", text)
    pass_match = re.search(r"pass\s+([^\s]+)", text)
    if not (host_match and user_match and pass_match):
        raise RuntimeError(f"Cannot parse {path}")
    return Connection(host_match.group(1), user_match.group(1), pass_match.group(1))


def build_archive() -> Path:
    fd, name = tempfile.mkstemp(prefix="inky-dashboard-", suffix=".tar.gz")
    os.close(fd)
    archive_path = Path(name)
    excludes = {
        ".git",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        "data",
    }

    with tarfile.open(archive_path, "w:gz") as archive:
        for path in ROOT.rglob("*"):
            rel = path.relative_to(ROOT)
            if any(part in excludes for part in rel.parts):
                continue
            if path.is_file():
                archive.add(path, arcname=str(rel))
    return archive_path


def connect(connection: Connection) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        connection.host,
        username=connection.user,
        password=connection.password,
        timeout=60,
        banner_timeout=60,
        auth_timeout=60,
    )
    return client


def run(client: paramiko.SSHClient, command: str, password: str | None = None, timeout: int = 300) -> str:
    display_command = command
    if password:
        command = f"printf '%s\\n' {shell_quote(password)} | sudo -S bash -lc {shell_quote(command)}"
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    output = stdout.read().decode("utf-8", errors="replace")
    error = stderr.read().decode("utf-8", errors="replace")
    status = stdout.channel.recv_exit_status()
    if status != 0:
        raise RuntimeError(f"Remote command failed ({status}): {display_command}\n{output}\n{error}")
    return output + error


def shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def upload(client: paramiko.SSHClient, local_path: Path, remote_path: str) -> None:
    sftp = client.open_sftp()
    try:
        sftp.put(str(local_path), remote_path)
    finally:
        sftp.close()


def upload_waveshare_driver(client: paramiko.SSHClient, remote_dir: str) -> None:
    package_dir = f"{remote_dir}/vendor/e-Paper/RaspberryPi_JetsonNano/python/lib/waveshare_epd"
    run(client, f"mkdir -p {package_dir}", timeout=60)
    sftp = client.open_sftp()
    try:
        init_data = io.BytesIO(b"")
        sftp.putfo(init_data, f"{package_dir}/__init__.py")
        for filename in WAVESHARE_FILES:
            with urllib.request.urlopen(f"{WAVESHARE_RAW}/{filename}", timeout=60) as response:
                data = io.BytesIO(response.read())
            sftp.putfo(data, f"{package_dir}/{filename}")
    finally:
        sftp.close()


def install(connection: Connection, smoke_test: bool) -> None:
    archive = build_archive()
    remote_archive = "/tmp/inky-dashboard.tar.gz"
    client = connect(connection)
    try:
        print(f"Connected to {connection.host} as {connection.user}")
        upload(client, archive, remote_archive)
        print("Uploaded application archive")

        sudo = connection.password
        run(client, f"mkdir -p {REMOTE_DIR} && chown {connection.user}:{connection.user} {REMOTE_DIR}", sudo)
        run(
            client,
            f"find {REMOTE_DIR} -mindepth 1 -maxdepth 1 ! -name data -exec rm -rf {{}} + && tar -xzf {remote_archive} -C {REMOTE_DIR}",
            sudo,
        )
        run(client, f"mkdir -p {REMOTE_DIR}/data/renders {REMOTE_DIR}/vendor", sudo)
        run(client, f"chown -R {connection.user}:{connection.user} {REMOTE_DIR}", sudo)

        print("Installing OS packages and enabling SPI")
        run(
            client,
            "apt-get update && apt-get install -y python3-venv python3-pip git && "
            "(raspi-config nonint do_spi 0 || true) && (modprobe spi_bcm2835 || true)",
            sudo,
            timeout=900,
        )

        print("Installing Python dependencies")
        run(
            client,
            f"cd {REMOTE_DIR} && python3 -m venv .venv && "
            ".venv/bin/python -m pip install --upgrade pip wheel setuptools && "
            ".venv/bin/python -m pip install -r requirements-pi.txt",
            timeout=1200,
        )

        print("Uploading Waveshare driver")
        upload_waveshare_driver(client, REMOTE_DIR)

        print("Installing systemd service")
        run(
            client,
            "(systemctl disable --now inkypi.service || true) && "
            f"cp {REMOTE_DIR}/systemd/{SERVICE_NAME} /etc/systemd/system/{SERVICE_NAME} && "
            "systemctl daemon-reload && systemctl enable inky-dashboard && systemctl restart inky-dashboard",
            sudo,
        )

        run(client, "test -e /dev/spidev0.0 || test -e /dev/spidev0.1", timeout=20)
        print("SPI device found")

        if smoke_test:
            print("Running display smoke test")
            run(client, f"cd {REMOTE_DIR} && PYTHONPATH={REMOTE_DIR} .venv/bin/python scripts/display_smoke_test.py --mode all", timeout=1200)

        time.sleep(2)
        status = run(client, "systemctl is-active inky-dashboard", sudo)
        print(f"Service status: {status.strip()}")
        print(f"Open http://{connection.host}:8080")
    finally:
        client.close()
        archive.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy Inky Dashboard to the Raspberry Pi.")
    parser.add_argument("--connect", type=Path, default=ROOT / "connect.txt")
    parser.add_argument("--smoke-test", action="store_true", help="Run physical display full/fast/partial smoke tests.")
    args = parser.parse_args()

    install(parse_connect(args.connect), args.smoke_test)


if __name__ == "__main__":
    main()
