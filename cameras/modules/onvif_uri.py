
#!/usr/bin/env python3

import os
import re
import json
import socket
import ipaddress
import subprocess
import importlib.util
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# ============================================================
# CONFIGURAÇÃO
# ============================================================

BASE = os.path.expanduser("~/WS-TERMUX-LAB")

ONVIF_FILE = os.path.join(
    BASE,
    "cameras/modules/onvif_uri.py"
)

# Portas utilizadas pela iCSee
PORTS = [8899, 554, 8554]

TIMEOUT = 1.0
MAX_WORKERS = 48

# Diretório de saída
SHARED = os.path.expanduser(
    "~/storage/shared/Documents"
)

if os.path.isdir(SHARED):
    OUT = os.path.join(SHARED, "WS-CAPTURES")
else:
    OUT = os.path.join(BASE, "capture", "WS-CAPTURES")

os.makedirs(OUT, exist_ok=True)


# ============================================================
# EXECUÇÃO DE COMANDOS
# ============================================================

def run(args, timeout=20):
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout
        )
    except Exception as error:
        print("[ERRO] Comando:", error)
        return None


def command_exists(command):
    from shutil import which
    return which(command) is not None


def stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# ============================================================
# DESCOBERTA DA REDE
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

        # Evita varreduras excessivamente grandes.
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

    with ThreadPoolExecutor(max_workers=3) as pool:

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
        "ports": sorted(found)
    }


def discover():
    local_ip, network = get_network()

    if not network:
        print("[ERRO] Não foi possível identificar a rede.")
        return []

    print(f"\n[REDE] IP local: {local_ip}")
    print(f"[REDE] Faixa: {network}")
    print("[SCAN] Procurando serviços ONVIF e RTSP...")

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
                    f"| Portas: {result['ports']}"
                )

    print(
        f"\n[SCAN] Finalizado: "
        f"{len(devices)} dispositivo(s)."
    )

    return devices


# ============================================================
# CONSULTA ONVIF
# ============================================================

def onvif_lookup(ip, port=8899):

    if not os.path.isfile(ONVIF_FILE):
        print("[ONVIF] Módulo não encontrado:")
        print(ONVIF_FILE)
        return None

    try:
        spec = importlib.util.spec_from_file_location(
            "ws_onvif_uri",
            ONVIF_FILE
        )

        if not spec or not spec.loader:
            print("[ONVIF] Não foi possível carregar o módulo.")
            return None

        module = importlib.util.module_from_spec(spec)

        spec.loader.exec_module(module)

        # Reutiliza o módulo ONVIF existente.
        return module.get_stream_uri(ip, port)

    except Exception as error:
        print("[ONVIF] Falha:", error)
        return None


# ============================================================
# CAPTURA RTSP
# ============================================================

def rtsp_capture(device, uri):

    ip = device["ip"]

    if not uri:
        print("[RTSP] Nenhuma URI disponível.")
        return None

    if not uri.lower().startswith("rtsp://"):
        print("[RTSP] URI inválida.")
        return None

    if not command_exists("ffmpeg"):
        print("[ERRO] FFmpeg não encontrado.")
        return None

    filename = f"CAM_{ip}_{stamp()}.jpg"

    final_path = os.path.join(
        OUT,
        filename
    )

    temp_path = final_path + ".part.jpg"

    print(f"[RTSP] Capturando imagem de {ip}...")

    result = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-rtsp_transport", "tcp",
            "-i", uri,
            "-frames:v", "1",
            "-q:v", "2",
            "-y", temp_path
        ],
        timeout=35
    )

    if not result or result.returncode != 0:

        if os.path.exists(temp_path):
            os.remove(temp_path)

        print("[RTSP] Falha na captura.")
        return None

    if not os.path.isfile(temp_path):
        print("[RTSP] Arquivo não foi criado.")
        return None

    if os.path.getsize(temp_path) < 100:
        os.remove(temp_path)
        print("[RTSP] Imagem inválida.")
        return None

    os.replace(
        temp_path,
        final_path
    )

    print(f"[CAPTURA] Salva: {final_path}")

    return final_path


# ============================================================
# RELATÓRIO
# ============================================================

def save_report(devices, captures):

    report = {
        "data": datetime.now().isoformat(
            timespec="seconds"
        ),
        "dispositivos": devices,
        "capturas": captures
    }

    path = os.path.join(
        OUT,
        f"RELATORIO_{stamp()}.json"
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

    print(f"[RELATÓRIO] {path}")


# ============================================================
# PRINCIPAL
# ============================================================

def main():

    print("""
========================================
       WS AUTO CAPTURE - ICSEE
========================================
Descoberta automática
Consulta ONVIF
Captura RTSP
Salvamento automático
========================================
""")

    if not command_exists("ffmpeg"):
        print("[ERRO] FFmpeg não está instalado.")
        return

    devices = discover()

    if not devices:
        print("[ERRO] Nenhum dispositivo encontrado.")
        return

    captures = []

    for device in devices:

        ip = device["ip"]
        ports = device["ports"]

        print(f"\n[DISPOSITIVO] {ip}")

        # Só tenta ONVIF quando a porta foi encontrada.
        if 8899 not in ports:
            print("[ONVIF] Porta 8899 não encontrada.")
            continue

        print("[ONVIF] Consultando automaticamente...")

        uri = onvif_lookup(ip, 8899)

        if not uri:
            print("[ONVIF] Não foi possível obter a URI.")
            continue

        print("[ONVIF] URI obtida.")

        result = rtsp_capture(
            device,
            uri
        )

        if result:
            captures.append({
                "ip": ip,
                "arquivo": result
            })

    save_report(
        devices,
        captures
    )

    print("""
========================================
             FINALIZADO
========================================
""")

    print(f"Dispositivos: {len(devices)}")
    print(f"Capturas: {len(captures)}")
    print(f"Diretório: {OUT}")


if __name__ == "__main__":
    main()
