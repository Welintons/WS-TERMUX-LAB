import requests
import xml.etree.ElementTree as ET

URL = "http://192.168.1.4:8899/onvif/media_service"
SOAP = "http://www.w3.org/2003/05/soap-envelope"
MEDIA = "http://www.onvif.org/ver10/media/wsdl"

body = "<trt:GetProfiles/>"

xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="{SOAP}" xmlns:trt="{MEDIA}">
<s:Body>{body}</s:Body>
</s:Envelope>'''

r = requests.post(
    URL,
    data=xml.encode(),
    headers={"Content-Type": "application/soap+xml; charset=utf-8"},
    timeout=8
)

print("HTTP:", r.status_code)
r.raise_for_status()

root = ET.fromstring(r.content)

for profile in root.iter():
    if profile.tag.split("}")[-1] != "Profiles":
        continue

    profile_token = profile.attrib.get("token")
    print("\nPERFIL:", profile_token)

    for child in profile.iter():
        if child.tag.split("}")[-1] == "PTZConfiguration":
            print("CONFIGURAÇÃO PTZ:", child.attrib)
            for item in child:
                if item.tag.split("}")[-1] in ("Name", "UseCount", "NodeToken"):
                    print(item.tag.split("}")[-1], "=", item.text)
