
cd ~/WS-TERMUX-LAB || exit 1
mkdir -p cameras/modules scripts

cat > cameras/modules/onvif_uri.py <<'PY'
#!/usr/bin/env python3

import sys
import subprocess
import importlib.util
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

if importlib.util.find_spec("requests") is None:
    print("[+] Instalando biblioteca requests...")
    subprocess.check_call([
        sys.executable, "-m", "pip", "install", "requests"
    ])

import requests

PORT = 8899
ENDPOINT = "/onvif/media_service"
TIMEOUT = 8

SOAP = """<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope
 xmlns:soap="http://www.w3.org/2003/05/soap-envelope"
 xmlns:trt="http://www.onvif.org/ver10/media/wsdl">
 <soap:Body>
  <trt:GetStreamUri>
   <trt:StreamSetup>
    <trt:Stream>RTP-Unicast</trt:Stream>
    <trt:Transport>
     <trt:Protocol>RTSP</trt:Protocol>
    </trt:Transport>
   </trt:StreamSetup>
   <trt:ProfileToken>000</trt:ProfileToken>
  </trt:GetStreamUri>
 </soap:Body>
</soap:Envelope>
"""

def get_stream_uri(ip, port=PORT):
    url = f"http://{ip}:{port}{ENDPOINT}"

    print("\n[ONVIF] Consultando:", url)

    try:
        resposta = requests.post(
            url,
            data=SOAP.encode("utf-8"),
            headers={
                "Content-Type": "application/soap+xml; charset=utf-8"
            },
            timeout=TIMEOUT
        )

        print("[ONVIF] HTTP:", resposta.status_code)

        if resposta.status_code != 200:
            print("[ONVIF] Resposta:", resposta.text[:400])
            return None

        raiz = ET.fromstring(resposta.content)
        uri = None

        for elemento in raiz.iter():
            if elemento.tag.endswith("Uri") and elemento.text:
                uri = elemento.text.strip()
                break

        if not uri:
            print("[ONVIF] URI RTSP não encontrada.")
            print(resposta.text[:400])
            return None

        partes = urlsplit(uri)

        print("[ONVIF] URI RTSP encontrada!")
        print("[ONVIF] Protocolo:", partes.scheme)
        print("[ONVIF] Host:", partes.hostname)
        print("[ONVIF] Porta:", partes.port or 554)
        print("[ONVIF] Caminho:", partes.path)

        if partes.username or partes.password:
            print("[ONVIF] URI contém informações de autenticação.")
        else:
            print("[ONVIF] URI sem credenciais.")

        return uri

    except requests.exceptions.Timeout:
        print("[ONVIF] Tempo esgotado.")
    except requests.exceptions.ConnectionError:
        print("[ONVIF] Conexão recusada ou indisponível.")
    except ET.ParseError:
        print("[ONVIF] Resposta XML inválida.")
    except Exception as erro:
        print("[ONVIF] ERRO:", erro)

    return None


def testar(ip):
    return get_stream_uri(ip)


if __name__ == "__main__":
    cameras = sys.argv[1:] or ["192.168.1.3", "192.168.1.135"]

    print("WS ICSEE LAB - TESTE ONVIF")

    for camera in cameras:
        get_stream_uri(camera)

    print("\nANÁLISE FINALIZADA.")
PY

cat > scripts/ws-auto-capture.py <<'PY'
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

BASE = os.path.expanduser("~/WS-TERMUX-LAB")
PORTS = [5555, 554, 8554]
TIMEOUT = 0.6
ONVIF_FILE = os.path.join(BASE, "cameras/modules/onvif_uri.py")


def documents_dir():
    path = os.path.expanduser("~/storage/shared/Documents")

    if os.path.isdir(path):
        return os.path.join(path, "WS-CAPTURES")

    print("\n[AVISO] Armazenamento compartilhado não configurado.")
    print("Execute no Termux: termux-setup-storage")
    return os.path.join(BASE, "capture", "WS-CAPTURES")


OUT = documents_dir()
os.makedirs(OUT, exist_ok=True)


def run(args, timeout=15):
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout
        )
    except Exception:
        return None


def get_network():
    result = run(["ip", "-o", "-4", "addr", "show"])

    if not result:
        return None, None

    for line in result.stdout.splitlines():
        if " lo " in line:
            continue

        match = re.search(r"inet ([0-9.]+/\d+)", line)

        if not match:
            continue

        interface = ipaddress.ip_interface(match.group(1))
        network = interface.network

        if not interface.ip.is_private:
            continue

        if network.prefixlen < 24:
            network = ipaddress.ip_network(
                f"{interface.ip}/24", strict=False
            )

        return str(interface.ip), network

    return None, None


def check_port(ip, port):
    try:
        with socket.create_connection((str(ip), port), TIMEOUT):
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

    if found:
        try:
            hostname = socket.gethostbyaddr(str(ip))[0]
        except Exception:
            hostname = "Desconhecido"

        return {
            "ip": str(ip),
            "hostname": hostname,
            "ports": sorted(found)
        }

    return None


def discover():
    local_ip, network = get_network()

    if not network:
        print("[ERRO] Não consegui identificar a rede local.")
        return []

    print(f"\n[REDE] Interface IP: {local_ip}")
    print(f"[REDE] Faixa: {network}")
    print("[SCAN] Verificando portas ADB e RTSP...")

    devices = []

    with ThreadPoolExecutor(max_workers=48) as pool:
        futures = {
            pool.submit(scan_host, ip): ip
            for ip in network.hosts()
            if str(ip) != local_ip
        }

        for future in as_completed(futures):
            result = future.result()

            if result:
                devices.append(result)

                print(
                    f"[ENCONTRADO] {result['ip']} "
                    f"| Portas: {result['ports']} "
                    f"| {result['hostname']}"
                )

    print(f"\n[SCAN] Finalizado. {len(devices)} dispositivo(s).")
    return devices


def shutil_which(command):
    from shutil import which
    return which(command)


def stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def adb_capture(device):
    ip = device["ip"]
    serial = f"{ip}:5555"

    if not shutil_which("adb"):
        print("[ADB] Comando adb não encontrado.")
        return None

    print(f"\n[ADB] Conectando a {serial}...")
    result = run(["adb", "connect", serial], timeout=15)

    if not result:
        print("[ADB] Falha na conexão.")
        return None

    print(result.stdout.strip())

    status = run(["adb", "devices"], timeout=10)

    if not status or not any(
        line.startswith(serial) and "\tdevice" in line
        for line in status.stdout.splitlines()
    ):
        print("[ADB] Dispositivo não autorizado ou indisponível.")
        return None

    filename = f"TV_{ip}_{stamp()}.png"
    remote = f"/sdcard/Download/{filename}"
    final_path = os.path.join(OUT, filename)
    temp_path = final_path + ".part"

    print("[ADB] Capturando diretamente no armazenamento da TV...")

    mkdir_result = run(
        ["adb", "-s", serial, "shell", "mkdir", "-p",
         "/sdcard/Download"],
        timeout=10
    )

    if not mkdir_result or mkdir_result.returncode != 0:
        print("[ADB] Não foi possível preparar a pasta na TV.")
        return None

    capture = run(
        ["adb", "-s", serial, "shell", "screencap", "-p", remote],
        timeout=25
    )

    if not capture or capture.returncode != 0:
        print("[ADB] Falha ao capturar a tela na TV.")
        return None

    print("[ADB] Captura feita. Copiando para o celular...")

    pull = run(
        ["adb", "-s", serial, "pull", remote, temp_path],
        timeout=30
    )

    if not pull or pull.returncode != 0:
        print("[ADB] Falha ao copiar o arquivo.")

        if os.path.exists(temp_path):
            os.remove(temp_path)

        return None

    try:
        with open(temp_path, "rb") as image:
            data = image.read()

        valid = (
            len(data) > 100
            and data.startswith(b"\x89PNG\r\n\x1a\n")
            and data[12:16] == b"IHDR"
            and b"IEND" in data[-20:]
        )

        if not valid:
            print("[ERRO] PNG inválido ou incompleto.")
            os.remove(temp_path)
            return None

        os.replace(temp_path, final_path)

        print(f"[OK] PNG validado: {final_path}")
        print(f"[OK] Tamanho: {len(data)} bytes")

        return final_path

    except Exception as error:
        print("[ERRO] Validação:", error)

        if os.path.exists(temp_path):
            os.remove(temp_path)

        return None

    finally:
        run(
            ["adb", "-s", serial, "shell", "rm", "-f", remote],
            timeout=10
        )


def onvif_lookup(ip):
    if not os.path.isfile(ONVIF_FILE):
        print("[ONVIF] Módulo não encontrado:", ONVIF_FILE)
        return None

    try:
        spec = importlib.util.spec_from_file_location(
            "ws_onvif_uri", ONVIF_FILE
        )

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        return module.get_stream_uri(ip)

    except Exception as error:
        print("[ONVIF] Falha ao carregar módulo:", error)
        return None


def rtsp_capture(device, port, url=None):
    ip = device["ip"]

    print(f"\n[RTSP] Serviço encontrado em {ip}:{port}")

    if not url:
        url = input(
            "Cole a URL RTSP completa (Enter para ignorar): "
        ).strip()

    if not url:
        return None

    if not url.lower().startswith("rtsp://"):
        print("[RTSP] URL inválida.")
        return None

    if not shutil_which("ffmpeg"):
        print("[RTSP] FFmpeg não encontrado.")
        return None

    filename = f"CAM_{ip}_{stamp()}.jpg"
    path = os.path.join(OUT, filename)

    print("[RTSP] Tentando capturar um frame...")

    result = run([
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-rtsp_transport", "tcp",
        "-i", url,
        "-frames:v", "1",
        "-q:v", "2",
        "-y", path
    ], timeout=30)

    if result and result.returncode == 0:
        if os.path.isfile(path) and os.path.getsize(path) > 100:
            print(f"[CAPTURA] Salva: {path}")
            return path

    if os.path.exists(path):
        os.remove(path)

    print("[RTSP] Não foi possível obter imagem.")
    return None


def save_report(devices, captures):
    report = {
        "data": datetime.now().isoformat(timespec="seconds"),
        "dispositivos": devices,
        "capturas": captures
    }

    path = os.path.join(OUT, f"RELATORIO_{stamp()}.json")

    with open(path, "w") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    print(f"\n[RELATÓRIO] {path}")


def main():
    print("""
========================================
          WS AUTO CAPTURE
========================================
Descoberta ADB, RTSP e consulta ONVIF
Capturas salvas em Documentos
========================================
""")

    if not shutil_which("adb"):
        print("[AVISO] ADB não está disponível.")

    if not shutil_which("ffmpeg"):
        print("[AVISO] FFmpeg não está disponível.")

    devices = discover()

    if not devices:
        input("\nNenhum serviço encontrado. ENTER para sair.")
        return

    captures = []

    for index, device in enumerate(devices, 1):
        print(
            f"\n[{index}] {device['ip']} "
            f"| {device['hostname']} "
            f"| {device['ports']}"
        )

        if 5555 in device["ports"]:
            answer = input("Tentar captura da TV via ADB? (s/N): ")

            if answer.lower() == "s":
                result = adb_capture(device)

                if result:
                    captures.append(result)

        for port in device["ports"]:
            if port not in (554, 8554):
                continue

            answer = input(
                f"\nConsultar ONVIF em {device['ip']}? (s/N): "
            )

            uri = None

            if answer.lower() == "s":
                uri = onvif_lookup(device["ip"])

            if uri:
                print("[ONVIF] URI obtida. Usar para captura?")
                use_uri = input("(s/N): ")

                if use_uri.lower() == "s":
                    result = rtsp_capture(device, port, uri)
                else:
                    result = None
            else:
                print("[RTSP] ONVIF não forneceu uma URI.")
                answer = input(
                    "Deseja informar a URL RTSP manualmente? (s/N): "
                )

                if answer.lower() == "s":
                    result = rtsp_capture(device, port)
                else:
                    result = None

            if result:
                captures.append(result)

    save_report(devices, captures)

    print("\n========================================")
    print(f"Dispositivos encontrados: {len(devices)}")
    print(f"Capturas realizadas: {len(captures)}")
    print(f"Diretório: {OUT}")
    print("========================================")


if __name__ == "__main__":
    main()
PY

chmod +x scripts/ws-auto-capture.py
chmod +x cameras/modules/onvif_uri.py

python -m py_compile scripts/ws-auto-capture.py cameras/modules/onvif_uri.py || exit 1

echo
echo "[OK] WS AUTO CAPTURE atualizado."
echo "[OK] Módulo ONVIF integrado."
echo "[OK] Sintaxe dos dois arquivos validada."
