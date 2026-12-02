import requests
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit, urlunsplit

IP = "192.168.1.4"
BASE = f"http://{IP}:8899/onvif/device_service"

SOAP = "http://www.w3.org/2003/05/soap-envelope"
DEVICE = "http://www.onvif.org/ver10/device/wsdl"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"
PTZ = "http://www.onvif.org/ver20/ptz/wsdl"

def local(tag):
    return tag.split("}")[-1]

def post(url, body):
    envelope = f'''<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="{SOAP}"
 xmlns:tds="{DEVICE}"
 xmlns:trt="{MEDIA}"
 xmlns:tptz="{PTZ}">
<s:Body>{body}</s:Body>
</s:Envelope>'''

    r = requests.post(
        url,
        data=envelope.encode(),
        headers={"Content-Type": "application/soap+xml; charset=utf-8"},
        timeout=8
    )
    print(f"HTTP {r.status_code} - {url}")
    r.raise_for_status()
    root = ET.fromstring(r.content)

    faults = [e for e in root.iter() if local(e.tag) == "Fault"]
    if faults:
        raise RuntimeError(ET.tostring(faults[0], encoding="unicode"))

    return root

def endpoint_camera(url):
    # Mantém porta e caminho anunciados, mas usa o IP da câmera.
    p = urlsplit(url)
    if p.scheme not in ("http", "https"):
        raise ValueError("Esquema de endpoint inesperado: " + url)
    return urlunsplit((p.scheme, f"{IP}:{p.port}" if p.port else IP,
                       p.path, p.query, p.fragment))

print("\n=== 1. CAPACIDADES ===")

root = post(
    BASE,
    "<tds:GetCapabilities><tds:Category>All</tds:Category></tds:GetCapabilities>"
)

services = {}

for item in root.iter():
    name = local(item.tag)
    if name in ("Media", "PTZ"):
        for child in item.iter():
            if local(child.tag) == "XAddr" and child.text:
                services[name] = endpoint_camera(child.text.strip())
                break

for name, url in services.items():
    print(name, ":", url)

if "Media" not in services:
    raise SystemExit("A câmera não anunciou serviço Media.")

print("\n=== 2. PERFIS DE VÍDEO ===")

root = post(services["Media"], "<trt:GetProfiles/>")

profiles = []

for item in root.iter():
    if local(item.tag) != "Profiles":
        continue

    token = item.attrib.get("token")
    name = None
    has_ptz = False

    for child in item.iter():
        if local(child.tag) == "Name":
            name = child.text
        if local(child.tag) == "PTZConfiguration":
            has_ptz = True

    if token:
        profiles.append((token, name, has_ptz))
        print(f"Perfil: {name} | token={token} | PTZ={has_ptz}")

if "PTZ" not in services:
    raise SystemExit("A câmera não anunciou serviço PTZ.")

print("\n=== 3. NÓS PTZ ===")

root = post(services["PTZ"], "<tptz:GetNodes/>")

for item in root.iter():
    if local(item.tag) == "PTZNode":
        print("Nó:", item.attrib)
        for child in item.iter():
            if local(child.tag) in ("URI", "XRange", "YRange"):
                print(" ", local(child.tag), child.attrib, child.text)

print("\n=== 4. POSIÇÃO ATUAL ===")

for token, name, has_ptz in profiles:
    if not has_ptz:
        continue

    body = f'''<tptz:GetStatus>
<tptz:ProfileToken>{token}</tptz:ProfileToken>
</tptz:GetStatus>'''

    try:
        root = post(services["PTZ"], body)

        for item in root.iter():
            if local(item.tag) in ("PanTilt", "Zoom"):
                print(local(item.tag), item.attrib)

    except Exception as e:
        print("Falha ao consultar perfil", token, ":", e)

print("\nDIAGNÓSTICO CONCLUÍDO. NENHUM MOVIMENTO FOI ENVIADO.")
