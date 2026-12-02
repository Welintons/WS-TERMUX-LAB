#!/usr/bin/env python3

import requests
import xml.etree.ElementTree as ET
import json
from datetime import datetime

IP = "192.168.1.3"
PORT = 8899
TIMEOUT = 6

BASE = f"http://{IP}:{PORT}"

SOAP = "http://www.w3.org/2003/05/soap-envelope"
DEVICE = "http://www.onvif.org/ver10/device/wsdl"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"
PTZ = "http://www.onvif.org/ver20/ptz/wsdl"
SCHEMA = "http://www.onvif.org/ver10/schema"

session = requests.Session()


def request(endpoint, action, body):

    envelope = f'''<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="{SOAP}"
 xmlns:tds="{DEVICE}"
 xmlns:trt="{MEDIA}"
 xmlns:tptz="{PTZ}"
 xmlns:tt="{SCHEMA}">
<s:Body>{body}</s:Body>
</s:Envelope>'''

    response = session.post(
        endpoint,
        data=envelope.encode(),
        headers={
            "Content-Type":
            f'application/soap+xml; charset=utf-8; action="{action}"'
        },
        timeout=TIMEOUT
    )

    response.raise_for_status()
    return ET.fromstring(response.content)


def find(root, name):

    return [
        item for item in root.iter()
        if item.tag.split("}")[-1] == name
    ]


def value(root, name):

    items = find(root, name)

    return [
        item.text.strip()
        for item in items
        if item.text
    ]


def main():

    report = {
        "camera": IP,
        "timestamp": datetime.now().isoformat(),
        "checks": {}
    }

    endpoint = BASE + "/onvif/device_service"

    print("=" * 48)
    print("WS PTZ - DIAGNOSTICO DE LEITURA")
    print("CAMERA:", IP)
    print("=" * 48)

    # 1. Informações do dispositivo

    print("\n[1] IDENTIFICACAO")

    try:

        root = request(
            endpoint,
            DEVICE + "/GetDeviceInformation",
            "<tds:GetDeviceInformation/>"
        )

        info = {}

        for field in [
            "Manufacturer",
            "Model",
            "FirmwareVersion",
            "SerialNumber",
            "HardwareId"
        ]:
            values = value(root, field)
            info[field] = values[0] if values else None
            print(f"{field}: {info[field]}")

        report["checks"]["device"] = info

    except Exception as error:

        print("[FALHA]", error)
        report["checks"]["device_error"] = str(error)

    # 2. Capacidades

    print("\n[2] CAPACIDADES ONVIF")

    try:

        root = request(
            endpoint,
            DEVICE + "/GetCapabilities",
            "<tds:GetCapabilities><tds:Category>All</tds:Category></tds:GetCapabilities>"
        )

        capabilities = {}

        for element in root.iter():

            name = element.tag.split("}")[-1]

            if name in ["XAddr", "PanTilt", "Zoom"]:
                capabilities.setdefault(name, []).append(
                    element.text or str(element.attrib)
                )

        report["checks"]["capabilities"] = capabilities

        for key, values in capabilities.items():
            print(key, ":", values)

    except Exception as error:

        print("[FALHA]", error)
        report["checks"]["capabilities_error"] = str(error)

    # 3. Perfis de vídeo

    print("\n[3] PERFIS ONVIF")

    media_endpoint = BASE + "/onvif/media_service"

    try:

        root = request(
            media_endpoint,
            MEDIA + "/GetProfiles",
            "<trt:GetProfiles/>"
        )

        profiles = []

        for profile in find(root, "Profiles"):

            item = {
                "token": profile.attrib.get("token"),
                "name": None,
                "ptz_configuration": None
            }

            for element in profile.iter():

                name = element.tag.split("}")[-1]

                if name == "Name":
                    item["name"] = element.text

                if name == "PTZConfiguration":
                    item["ptz_configuration"] = element.attrib

            profiles.append(item)

            print(json.dumps(item, ensure_ascii=False))

        report["checks"]["profiles"] = profiles

    except Exception as error:

        print("[FALHA]", error)
        report["checks"]["profiles_error"] = str(error)

    # 4. Serviços PTZ

    print("\n[4] SERVICO PTZ")

    ptz_endpoint = BASE + "/onvif/ptz_service"

    try:

        root = request(
            ptz_endpoint,
            PTZ + "/GetNodes",
            "<tptz:GetNodes/>"
        )

        nodes = []

        for node in find(root, "PTZNode"):

            item = {
                "attributes": node.attrib,
                "pan_tilt_spaces": [],
                "zoom_spaces": []
            }

            for element in node.iter():

                name = element.tag.split("}")[-1]

                if name == "URI":
                    uri = element.text

                    if uri:
                        if "zoom" in uri.lower():
                            item["zoom_spaces"].append(uri)
                        else:
                            item["pan_tilt_spaces"].append(uri)

            nodes.append(item)
            print(json.dumps(item, ensure_ascii=False))

        report["checks"]["ptz_nodes"] = nodes

    except Exception as error:

        print("[FALHA]", error)
        report["checks"]["ptz_nodes_error"] = str(error)

    # 5. Posição atual

    print("\n[5] POSICAO ATUAL")

    tokens = report["checks"].get("profiles", [])

    positions = []

    for profile in tokens:

        token = profile.get("token")

        if not token or not profile.get("ptz_configuration"):
            continue

        body = f'''
<tptz:GetStatus>
 <tptz:ProfileToken>{token}</tptz:ProfileToken>
</tptz:GetStatus>'''

        try:

            root = request(
                ptz_endpoint,
                PTZ + "/GetStatus",
                body
            )

            position = {}

            for element in root.iter():

                name = element.tag.split("}")[-1]

                if name in ["PanTilt", "Zoom"]:
                    position[name] = element.attrib

            positions.append({
                "profile": token,
                "position": position
            })

            print(token, position)

        except Exception as error:

            print(f"[FALHA STATUS {token}]", error)

    report["checks"]["positions"] = positions

    # 6. Limites

    print("\n[6] LIMITES DE MOVIMENTO")

    try:

        root = request(
            ptz_endpoint,
            PTZ + "/GetConfigurationOptions",
            "<tptz:GetConfigurationOptions><tptz:ConfigurationToken>000</tptz:ConfigurationToken></tptz:GetConfigurationOptions>"
        )

        limits = []

        for element in root.iter():

            name = element.tag.split("}")[-1]

            if name in ["XRange", "YRange", "URI"]:
                limits.append({
                    "name": name,
                    "attributes": element.attrib,
                    "value": element.text
                })

        report["checks"]["limits"] = limits

        for item in limits:
            print(item)

    except Exception as error:

        print("[INFORMACAO] Limites não consultados:", error)
        report["checks"]["limits_error"] = str(error)

    # Relatório

    output = (
        f"~/WS-TERMUX-LAB/diagnostico_{IP.replace('.', '_')}.json"
    )

    import os
    output = os.path.expanduser(output)

    with open(output, "w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            indent=2,
            ensure_ascii=False
        )

    print("\n================================")
    print("DIAGNOSTICO FINALIZADO")
    print("RELATORIO:", output)
    print("NENHUM COMANDO DE MOVIMENTO ENVIADO")
    print("================================")


if __name__ == "__main__":
    main()
