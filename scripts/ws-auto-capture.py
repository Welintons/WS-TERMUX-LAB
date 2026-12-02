
#!/usr/bin/env python3

import os
import re
import json
import socket
import ipaddress
import subprocess
import importlib.util
import shutil
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# ============================================================
# WS AUTO CAPTURE - HYBRID
# CÂMERAS RTSP/ONVIF + TV ANDROID ADB
# ============================================================

BASE = os.path.expanduser("~/WS-TERMUX-LAB")

ONVIF_FILE = os.path.join(
    BASE, "cameras/modules/onvif_uri.py"
)

PORTS = [5555, 554, 8554, 8899]

TIMEOUT = 0.8
MAX_WORKERS = 48

SHARED = os.path.expanduser(
    "~/storage/shared/Documents"
)

if os.path.isdir(SHARED):
    OUT = os.path.join(SHARED, "WS-CAPTURES")
else:
    OUT = os.path.join(BASE, "capture", "WS-CAPTURES")

os.makedirs(OUT, exist_ok=True)

RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")


# ============================================================
# UTILITÁRIOS
# ============================================================

def run(args, timeout=25):
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout
        )
    except subprocess.TimeoutExpired:
        print("[TIMEOUT]", args[0])
    except Exception as error:
        print("[ERRO]", error)

    return None


def stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def valid_file(path, minimum=100):
    return (
        os.path.isfile(path)
        and os.path.getsize(path) > minimum
    )


# ============================================================
# REDE
# ============================================================

def get_network():

    result = run(["ip", "-o", "-4", "addr", "show"])

    if not result:
        return None, None

    for line in result.stdout.splitlines():

        if " lo " in line:
            continue

        match = re.search(
            r"inet ([0-9.]+/\d+)",
            line
        )

        if not match:
            continue

        interface = ipaddress.ip_interface(
            match.group(1)
        )

        if not interface.ip.is_private:
            continue

        network = interface.network

        if network.prefixlen < 24:
            network = ipaddress.ip_network(
                f"{interface.ip}/24",
                strict=False
            )

        return str(interface.ip), network

    return None, None


def check_port(ip, port):

    try:
        with socket.create_connection(
            (str(ip), port),
            timeout=TIMEOUT
        ):
            return port

    except OSError:
        return None


def scan_host(ip):

    found = []

    with ThreadPoolExecutor(max_workers=4) as pool:

        futures = [
            pool.submit(check_port, ip, port)
            for port in PORTS
        ]

        for future in as_completed(futures):

            port = future.result()

            if port:
                found.append(port)

    if not found:
        return None

    try:
        hostname = socket.gethostbyaddr(
            str(ip)
        )[0]
    except Exception:
        hostname = "Desconhecido"

    return {
        "ip": str(ip),
        "hostname": hostname,
        "ports": sorted(found),
        "tipo": [],
        "status": "Encontrado"
    }


def discover():

    local_ip, network = get_network()

    if not network:
        print("[ERRO] Rede local não identificada.")
        return []

    print("\n[REDE]", local_ip)
    print("[FAIXA]", network)
    print("[SCAN] Procurando dispositivos...")

    devices = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as pool:

        futures = {
            pool.submit(scan_host, ip): ip
            for ip in network.hosts()
            if str(ip) != local_ip
        }

        for future in as_completed(futures):

            try:
                result = future.result()
            except Exception:
                continue

            if result:
                devices.append(result)

                print(
                    f"[ENCONTRADO] {result['ip']} "
                    f"| PORTAS {result['ports']}"
                )

    devices.sort(key=lambda item: ipaddress.ip_address(item["ip"]))

    print(
        f"\n[SCAN] {len(devices)} dispositivo(s) encontrados."
    )

    return devices


# ============================================================
# ONVIF
# ============================================================

def load_onvif():

    if not os.path.isfile(ONVIF_FILE):
        print("[ONVIF] Módulo não encontrado.")
        return None

    try:
        spec = importlib.util.spec_from_file_location(
            "ws_onvif_uri",
            ONVIF_FILE
        )

        if not spec or not spec.loader:
            return None

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        return module

    except Exception as error:
        print("[ONVIF] Erro ao carregar:", error)
        return None


def onvif_lookup(module, ip):

    if not module:
        return None

    print(f"\n[ONVIF] Consultando {ip}:8899")

    try:
        return module.get_stream_uri(ip, 8899)

    except Exception as error:
        print("[ONVIF] Falha:", error)
        return None


# ============================================================
# CAPTURA RTSP
# ============================================================

def rtsp_capture(device, uri):

    ip = device["ip"]

    if not uri or not uri.lower().startswith("rtsp://"):
        return None

    if not shutil.which("ffmpeg"):
        print("[RTSP] FFmpeg não encontrado.")
        return None

    filename = f"CAM_{ip}_{RUN_ID}.jpg"

    final_path = os.path.join(OUT, filename)
    temp_path = final_path + ".part.jpg"

    print(f"[RTSP] Capturando {ip}...")

    result = run([
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-rtsp_transport", "tcp",
        "-i", uri,
        "-frames:v", "1",
        "-q:v", "2",
        "-y", temp_path
    ], timeout=40)

    if (
        result
        and result.returncode == 0
        and valid_file(temp_path)
    ):

        os.replace(temp_path, final_path)

        print("[OK] IMAGEM RTSP:", final_path)

        return final_path

    if os.path.exists(temp_path):
        os.remove(temp_path)

    print("[RTSP] Não foi possível capturar", ip)

    return None


# ============================================================
# CAPTURA ADB
# ============================================================

def adb_capture(device):

    ip = device["ip"]
    serial = f"{ip}:5555"

    if not shutil.which("adb"):
        print("[ADB] ADB não encontrado.")
        return None

    print(f"\n[ADB] Conectando {serial}...")

    connection = run(
        ["adb", "connect", serial],
        timeout=15
    )

    if connection:
        print("[ADB]", connection.stdout.strip())

    status = run(
        ["adb", "devices"],
        timeout=10
    )

    if not status:
        return None

    authorized = False

    for line in status.stdout.splitlines():

        parts = line.split()

        if len(parts) >= 2 and parts[0] == serial:

            if parts[1] == "device":
                authorized = True

            elif parts[1] == "unauthorized":
                print("[ADB] Autorização pendente na TV.")

            elif parts[1] == "offline":
                print("[ADB] Dispositivo offline.")

    if not authorized:
        print("[ADB] Não autorizado. Ignorando.")
        return None

    filename = f"TV_{ip}_{RUN_ID}.png"

    final_path = os.path.join(OUT, filename)
    temp_path = final_path + ".part"

    remote = f"/sdcard/Download/{filename}"

    print("[ADB] Capturando tela...")

    try:

        mkdir = run([
            "adb", "-s", serial,
            "shell", "mkdir", "-p",
            "/sdcard/Download"
        ])

        if not mkdir or mkdir.returncode != 0:
            return None

        capture = run([
            "adb", "-s", serial,
            "shell", "screencap", "-p",
            remote
        ], timeout=25)

        if not capture or capture.returncode != 0:
            print("[ADB] Falha no screencap.")
            return None

        pull = run([
            "adb", "-s", serial,
            "pull", remote, temp_path
        ], timeout=30)

        if not pull or pull.returncode != 0:
            print("[ADB] Falha na transferência.")
            return None

        with open(temp_path, "rb") as image:
            data = image.read()

        valid = (
            len(data) > 100
            and data.startswith(b"\x89PNG\r\n\x1a\n")
            and data[12:16] == b"IHDR"
            and b"IEND" in data[-20:]
        )

        if not valid:
            print("[ADB] PNG inválido.")
            return None

        os.replace(temp_path, final_path)

        print("[OK] PRINT ADB:", final_path)

        return final_path

    except Exception as error:
        print("[ADB] Erro:", error)
        return None

    finally:

        if os.path.exists(temp_path):
            os.remove(temp_path)

        run([
            "adb", "-s", serial,
            "shell", "rm", "-f", remote
        ], timeout=10)


# ============================================================
# PROCESSAMENTO AUTOMÁTICO
# ============================================================

def process_device(device, onvif_module):

    ip = device["ip"]
    ports = device["ports"]

    captures = []

    print("\n" + "=" * 45)
    print("[DISPOSITIVO]", ip)
    print("[PORTAS]", ports)

    # ADB
    if 5555 in ports:

        device["tipo"].append("ANDROID_ADB")

        print("[IDENTIFICAÇÃO] Possível TV Android.")

        result = adb_capture(device)

        if result:
            captures.append({
                "tipo": "ADB",
                "arquivo": result
            })

    # Câmera / ONVIF / RTSP
    camera_ports = [p for p in ports if p in (554, 8554, 8899)]

    if camera_ports:

        device["tipo"].append("CAMERA")

        print("[IDENTIFICAÇÃO] Serviço de câmera possível.")

        # Tenta ONVIF mesmo quando 8899 não respondeu
        # mas outra porta de câmera foi encontrada.
        uri = onvif_lookup(onvif_module, ip)

        if uri:

            result = rtsp_capture(device, uri)

            if result:
                captures.append({
                    "tipo": "RTSP",
                    "arquivo": result
                })

        else:
            print(
                "[CAMERA] URI não obtida pelo ONVIF."
            )

            print(
                "[CAMERA] RTSP aberto não garante "
                "que o endereço do stream seja conhecido."
            )

    if not device["tipo"]:
        device["tipo"].append("SERVICO_DESCONHECIDO")

    device["capturas"] = captures

    if captures:
        device["status"] = "Captura realizada"
    else:
        device["status"] = "Sem captura"

    return device


# ============================================================
# RELATÓRIO
# ============================================================

def save_report(devices):

    captures = []

    for device in devices:
        captures.extend([
            {
                "ip": device["ip"],
                **capture
            }
            for capture in device.get("capturas", [])
        ])

    report = {
        "data": datetime.now().isoformat(
            timespec="seconds"
        ),
        "total_dispositivos": len(devices),
        "total_capturas": len(captures),
        "dispositivos": devices,
        "capturas": captures
    }

    path = os.path.join(
        OUT,
        f"RELATORIO_{RUN_ID}.json"
    )

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=2,
            ensure_ascii=False
        )

    print("\n[RELATÓRIO]", path)


# ============================================================
# MAIN
# ============================================================

def main():

    print("""
============================================
          WS AUTO CAPTURE HYBRID
============================================
    DESCOBERTA DE DISPOSITIVOS
    CAPTURA DE CÂMERAS RTSP
    CAPTURA DE TV ANDROID ADB
    SALVAMENTO AUTOMÁTICO
============================================
""")

    if not shutil.which("adb"):
        print("[AVISO] ADB indisponível.")

    if not shutil.which("ffmpeg"):
        print("[AVISO] FFmpeg indisponível.")

    onvif_module = load_onvif()

    devices = discover()

    if not devices:
        print("[FINAL] Nenhum dispositivo encontrado.")
        return

    print("\n[PROCESSAMENTO] Iniciando capturas automáticas.")

    processed = []

    for device in devices:

        try:
            result = process_device(
                device,
                onvif_module
            )

            processed.append(result)

        except Exception as error:
            print("[ERRO DISPOSITIVO]", device["ip"], error)
            device["status"] = "Erro de processamento"
            processed.append(device)

    save_report(processed)

    total = sum(
        len(d.get("capturas", []))
        for d in processed
    )

    print("""
============================================
                 RESULTADO
============================================
""")

    print("Dispositivos encontrados:", len(processed))
    print("Capturas realizadas:", total)

    for device in processed:

        print(
            device["ip"],
            "|",
            device["tipo"],
            "|",
            device["status"]
        )

    print("\n[ARQUIVOS]", OUT)
    print("[FINAL] Execução concluída.")


if __name__ == "__main__":
    main()

