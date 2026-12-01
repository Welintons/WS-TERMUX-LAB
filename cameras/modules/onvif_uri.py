#!/usr/bin/env python3

import sys
import subprocess
import importlib.util

if importlib.util.find_spec("requests") is None:
    print("[+] Instalando biblioteca requests...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])

import requests
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

CAMERAS = ["192.168.1.3", "192.168.1.135"]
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

def testar(ip):
    url = f"http://{ip}:{PORT}{ENDPOINT}"

    print("\n" + "=" * 45)
    print("ANALISANDO:", ip)
    print("ENDPOINT:", url)
    print("=" * 45)

    try:
        resposta = requests.post(
            url,
            data=SOAP.encode("utf-8"),
            headers={
                "Content-Type": "application/soap+xml; charset=utf-8"
            },
            timeout=TIMEOUT
        )

        print("HTTP:", resposta.status_code)

        if resposta.status_code != 200:
            print("Resposta:", resposta.text[:600])
            return

        raiz = ET.fromstring(resposta.content)
        uri = None

        for elemento in raiz.iter():
            if elemento.tag.endswith("Uri") and elemento.text:
                uri = elemento.text.strip()
                break

        if not uri:
            print("URI RTSP não encontrada.")
            print(resposta.text[:600])
            return

        partes = urlsplit(uri)

        print("\nURI RTSP:", uri)
        print("Protocolo:", partes.scheme)
        print("Host:", partes.hostname)
        print("Porta:", partes.port or 554)
        print("Caminho:", partes.path)

        if partes.username or partes.password:
            print("A URI contém informações de autenticação.")
        else:
            print("A URI não contém credenciais.")

    except requests.exceptions.Timeout:
        print("ERRO: tempo esgotado.")

    except requests.exceptions.ConnectionError:
        print("ERRO: conexão recusada ou indisponível.")

    except ET.ParseError:
        print("ERRO: resposta XML inválida.")

    except Exception as erro:
        print("ERRO:", erro)


if __name__ == "__main__":
    print("WS ICSEE LAB - TESTE ONVIF")
    for camera in CAMERAS:
        testar(camera)

    print("\nANÁLISE FINALIZADA.")
