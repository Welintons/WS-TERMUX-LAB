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
