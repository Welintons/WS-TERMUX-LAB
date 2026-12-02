#!/usr/bin/env python3

import os
import re
import time
import socket
import ipaddress
import requests
import xml.etree.ElementTree as ET

from concurrent.futures import ThreadPoolExecutor, as_completed
from xml.sax.saxutils import escape
from datetime import datetime

# ============================================================
# WS 360 TESTE
# Controle PTZ ONVIF
# ============================================================

PORTS = [8899, 554, 8554]

DURATION = 3
VELOCITY = 1.0
TIMEOUT = 4

SOAP = "http://www.w3.org/2003/05/soap-envelope"
DEVICE = "http://www.onvif.org/ver10/device/wsdl"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"
PTZ = "http://www.onvif.org/ver20/ptz/wsdl"
SCHEMA = "http://www.onvif.org/ver10/schema"

HEADERS_BASE = "application/soap+xml; charset=utf-8"

OUT = os.path.expanduser(
    "~/storage/shared/Documents/WS-CAPTURES"
)

if not os.path.isdir(os.path.dirname(OUT)):
    OUT = os.path.expanduser(
        "~/WS-TERMUX-LAB/capture/WS-CAPTURES"
    )

os.makedirs(OUT, exist_ok=True)

RESULTS = []


# ============================================================
# SOAP
# ============================================================

def soap_request(url, action, body):

    envelope = f"""<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="{SOAP}"
 xmlns:tds="{DEVICE}"
 xmlns:trt="{MEDIA}"
 xmlns:tptz="{PTZ}"
 xmlns:tt="{SCHEMA}">
 <s:Body>
  {body}
 </s:Body>
</s:Envelope>"""

    headers = {
        "Content-Type": (
            HEADERS_BASE +
            f'; action="{action}"'
        )
    }

    response = requests.post(
        url,
        data=envelope.encode("utf-8"),
        headers=headers,
        timeout=TIMEOUT
    )

    response.raise_for_status()

    return ET.fromstring(response.content)


def find_text(root, name):

    for element in root.iter():
        if element.tag.split("}")[-1] == name:
            if element.text:
                return element.text.strip()

    return None


def find_all(root, name):

    return [
        element
        for element in root.iter()
        if element.tag.split("}")[-1] == name
    ]


# ============================================================
# DESCOBERTA DE REDE
# ============================================================

def get_network():

    import subprocess

    result = subprocess.run(
        ["ip", "-o", "-4", "addr", "show"],
        capture_output=True,
        text=True
    )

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
            timeout=1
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

    return {
        "ip": str(ip),
        "ports": sorted(found)
    }


def discover():

    local_ip, network = get_network()

    if not network:
        print("[ERRO] Não foi possível identificar a rede.")
        return []

    print(f"[REDE] IP: {local_ip}")
    print(f"[FAIXA] {network}")
    print("[SCAN] Procurando câmeras...")

    devices = []

    with ThreadPoolExecutor(max_workers=48) as pool:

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
                    f"| {result['ports']}"
                )

    devices.sort(
        key=lambda item: ipaddress.ip_address(item["ip"])
    )

    print(f"[SCAN] {len(devices)} dispositivo(s).")

    return devices


# ============================================================
# DESCOBERTA DOS SERVIÇOS ONVIF
# ============================================================

def get_services(ip):

    endpoints = [
        f"http://{ip}:8899/onvif/device_service",
        f"http://{ip}:8899/onvif/device_service/",
        f"http://{ip}:8899/onvif/media_service"
    ]

    body = """
<tds:GetCapabilities>
 <tds:Category>All</tds:Category>
</tds:GetCapabilities>
"""

    action = DEVICE + "/GetCapabilities"

    for endpoint in endpoints:

        try:
            root = soap_request(
                endpoint,
                action,
                body
            )

            media_url = None
            ptz_url = None

            for element in root.iter():

                tag = element.tag.split("}")[-1]

                if tag != "XAddr" or not element.text:
                    continue

                parent = element

                # Identifica o serviço pelo elemento pai.
                service_name = None

                for candidate in root.iter():

                    if element in list(candidate):
                        service_name = candidate.tag.split("}")[-1]
                        break

                if service_name == "Media":
                    media_url = element.text.strip()

                elif service_name == "PTZ":
                    ptz_url = element.text.strip()

            if media_url and ptz_url:
                return endpoint, media_url, ptz_url

            # Alguns equipamentos retornam XAddr
            # sem a estrutura completa esperada.
            if root is not None:
                media_candidates = []
                ptz_candidates = []

                for element in root.iter():

                    tag = element.tag.split("}")[-1]

                    if tag != "XAddr" or not element.text:
                        continue

                    parent_text = element.text.strip()

                    if "ptz" in parent_text.lower():
                        ptz_candidates.append(parent_text)

                    elif "media" in parent_text.lower():
                        media_candidates.append(parent_text)

                if media_candidates and ptz_candidates:
                    return (
                        endpoint,
                        media_candidates[0],
                        ptz_candidates[0]
                    )

        except Exception:
            continue

    return None, None, None


# ============================================================
# PERFIL PTZ
# ============================================================

def get_ptz_profile(media_url):

    body = "<trt:GetProfiles/>"

    root = soap_request(
        media_url,
        MEDIA + "/GetProfiles",
        body
    )

    for profile in find_all(root, "Profiles"):

        token = profile.attrib.get("token")

        ptz_config = None

        for element in profile.iter():

            if element.tag.split("}")[-1] == "PTZConfiguration":
                ptz_config = element
                break

        if token and ptz_config is not None:
            return token

    return None


# ============================================================
# MOVIMENTO PTZ
# ============================================================

def stop_camera(ptz_url, token):

    body = f"""
<tptz:Stop>
 <tptz:ProfileToken>{escape(token)}</tptz:ProfileToken>
 <tptz:PanTilt>true</tptz:PanTilt>
 <tptz:Zoom>true</tptz:Zoom>
</tptz:Stop>
"""

    soap_request(
        ptz_url,
        PTZ + "/Stop",
        body
    )

    print("[PTZ] Movimento interrompido.")


def move_camera(ptz_url, token, direction):

    velocity = -VELOCITY if direction == "ESQUERDA" else VELOCITY

    body = f"""
<tptz:ContinuousMove>
 <tptz:ProfileToken>{escape(token)}</tptz:ProfileToken>
 <tptz:Velocity>
  <tt:PanTilt x="{velocity}" y="0"/>
 </tptz:Velocity>
 <tptz:Timeout>PT{DURATION}S</tptz:Timeout>
</tptz:ContinuousMove>
"""

    print(
        f"[PTZ] {direction} durante {DURATION} segundos."
    )

    soap_request(
        ptz_url,
        PTZ + "/ContinuousMove",
        body
    )

    time.sleep(DURATION)

    stop_camera(ptz_url, token)


def run_camera(device):

    ip = device["ip"]

    print("\n" + "=" * 45)
    print(f"[CÂMERA] {ip}")

    if 8899 not in device["ports"]:
        print("[IGNORADA] Porta ONVIF não encontrada.")
        return {
            "ip": ip,
            "status": "SEM_ONVIF"
        }

    ptz_url = None
    token = None

    try:

        print("[ONVIF] Identificando serviços...")

        endpoint, media_url, ptz_url = get_services(ip)

        if not ptz_url or not media_url:
            print("[IGNORADA] Serviço PTZ não identificado.")

            return {
                "ip": ip,
                "status": "SEM_SERVICO_PTZ"
            }

        print("[ONVIF] Serviço PTZ encontrado.")

        token = get_ptz_profile(media_url)

        if not token:
            print("[IGNORADA] Perfil sem configuração PTZ.")

            return {
                "ip": ip,
                "status": "SEM_PERFIL_PTZ"
            }

        print("[PTZ] Perfil compatível encontrado.")

        # Ciclo: esquerda e depois direita.
        move_camera(
            ptz_url,
            token,
            "ESQUERDA"
        )

        move_camera(
            ptz_url,
            token,
            "DIREITA"
        )

        print("[OK] Ciclo concluído.")

        return {
            "ip": ip,
            "status": "MOVIMENTO_CONCLUIDO"
        }

    except KeyboardInterrupt:
        raise

    except Exception as error:

        print("[ERRO]", str(error))

        return {
            "ip": ip,
            "status": "ERRO",
            "detalhe": str(error)
        }

    finally:

        if ptz_url and token:
            try:
                stop_camera(ptz_url, token)
            except Exception as error:
                print("[AVISO] Não foi possível confirmar STOP:", error)


# ============================================================
# RELATÓRIO
# ============================================================

def save_report(devices):

    filename = (
        "WS_360_" +
        datetime.now().strftime("%Y%m%d_%H%M%S") +
        ".json"
    )

    path = os.path.join(OUT, filename)

    report = {
        "data": datetime.now().isoformat(
            timespec="seconds"
        ),
        "duracao_por_direcao": DURATION,
        "velocidade_solicitada": VELOCITY,
        "dispositivos": devices
    }

    with open(path, "w", encoding="utf-8") as file:
        import json
        json.dump(
            report,
            file,
            indent=2,
            ensure_ascii=False
        )

    print(f"\n[RELATORIO] {path}")


# ============================================================
# PRINCIPAL
# ============================================================

def main():

    print("""
============================================
             WS 360 TESTE
============================================
DESCOBERTA AUTOMATICA
IDENTIFICACAO ONVIF PTZ
MOVIMENTO PARA ESQUERDA
MOVIMENTO PARA DIREITA
PARADA DE SEGURANCA
============================================
""")

    devices = discover()

    if not devices:
        print("[ERRO] Nenhum dispositivo encontrado.")
        return

    ptz_devices = [
        device for device in devices
        if 8899 in device["ports"]
    ]

    print(
        f"\n[RESULTADO] {len(devices)} dispositivo(s) encontrados."
    )
    print(
        f"[RESULTADO] {len(ptz_devices)} com porta ONVIF candidata."
    )

    if not ptz_devices:
        print("[FIM] Nenhuma câmera ONVIF candidata.")
        return

    print("""
ATENCAO:
As cameras PTZ compativeis serao movimentadas.
O movimento sera de 3 segundos para cada lado.
""")

    confirm = input(
        "Digite MOVIMENTAR para iniciar: "
    ).strip()

    if confirm != "MOVIMENTAR":
        print("[CANCELADO] Nenhuma câmera foi movimentada.")
        return

    results = []

    try:

        for device in ptz_devices:
            result = run_camera(device)
            results.append(result)

    except KeyboardInterrupt:

        print("\n[INTERRUPCAO] Solicitando parada.")
        raise

    finally:

        if results:
            save_report(results)

    print("""
============================================
                 FINALIZADO
============================================
""")

    for result in results:
        print(
            result["ip"],
            "|",
            result["status"]
        )


if __name__ == "__main__":
    main()
