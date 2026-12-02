import requests
import xml.etree.ElementTree as ET

URL = "http://192.168.1.4:8899/onvif/ptz_service"
SOAP = "http://www.w3.org/2003/05/soap-envelope"
PTZ = "http://www.onvif.org/ver20/ptz/wsdl"

def local(tag):
    return tag.split("}")[-1]

body = """
<tptz:GetConfigurationOptions>
    <tptz:ConfigurationToken>PTZConfigurationToken</tptz:ConfigurationToken>
</tptz:GetConfigurationOptions>
"""

envelope = f'''<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="{SOAP}" xmlns:tptz="{PTZ}">
<s:Body>{body}</s:Body>
</s:Envelope>'''

r = requests.post(
    URL,
    data=envelope.encode(),
    headers={"Content-Type": "application/soap+xml; charset=utf-8"},
    timeout=8
)

print("HTTP:", r.status_code)
print(r.text[:12000])

if r.status_code == 200:
    root = ET.fromstring(r.content)
    print("\n=== LIMITES ENCONTRADOS ===")

    for item in root.iter():
        name = local(item.tag)

        if name in ("PanTiltLimits", "ZoomLimits",
                    "XRange", "YRange", "URI",
                    "Min", "Max", "Speed"):
            print(name, item.attrib, item.text)
