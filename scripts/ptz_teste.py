
import requests
import time
import xml.etree.ElementTree as ET

IP = "192.168.1.4"
URL = f"http://{IP}:8899/onvif/ptz_service"

SOAP = "http://www.w3.org/2003/05/soap-envelope"
PTZ = "http://www.onvif.org/ver20/ptz/wsdl"
TT = "http://www.onvif.org/ver10/schema"

PROFILE = "000"
SPACE = "http://www.onvif.org/ver10/tptz/PanTiltSpaces/VelocityGenericSpace"

def enviar(body):
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="{SOAP}" xmlns:tptz="{PTZ}" xmlns:tt="{TT}">
<s:Body>{body}</s:Body>
</s:Envelope>'''

    r = requests.post(
        URL,
        data=xml.encode(),
        headers={"Content-Type": "application/soap+xml; charset=utf-8"},
        timeout=5
    )

    print("HTTP:", r.status_code)
    r.raise_for_status()

    root = ET.fromstring(r.content)
    for item in root.iter():
        if item.tag.split("}")[-1] == "Fault":
            raise RuntimeError(ET.tostring(item, encoding="unicode"))

    return root

def consultar():
    body = f'''
<tptz:GetStatus>
<tptz:ProfileToken>{PROFILE}</tptz:ProfileToken>
</tptz:GetStatus>'''

    root = enviar(body)

    for item in root.iter():
        nome = item.tag.split("}")[-1]
        if nome in ("PanTilt", "Zoom") and item.attrib:
            print(nome, item.attrib)

print("POSIÇÃO ANTES:")
consultar()

try:
    print("\nMOVENDO PARA A ESQUERDA...")
    enviar(f'''
<tptz:ContinuousMove>
<tptz:ProfileToken>{PROFILE}</tptz:ProfileToken>
<tptz:Velocity>
<tt:PanTilt x="-0.15" y="0" space="{SPACE}"/>
</tptz:Velocity>
<tptz:Timeout>PT1S</tptz:Timeout>
</tptz:ContinuousMove>''')

    time.sleep(1)

finally:
    print("\nENVIANDO PARADA...")
    enviar(f'''
<tptz:Stop>
<tptz:ProfileToken>{PROFILE}</tptz:ProfileToken>
<tptz:PanTilt>true</tptz:PanTilt>
<tptz:Zoom>true</tptz:Zoom>
</tptz:Stop>''')

print("\nPOSIÇÃO DEPOIS:")
consultar()

print("\nTESTE FINALIZADO")

