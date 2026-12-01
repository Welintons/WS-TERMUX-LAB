#!/usr/bin/env python3
# WS WIFI CUT - Network Administration
# Diagnóstico e controle administrativo da rede própria.

import os
import re
import json
import socket
import subprocess
import urllib.request
from datetime import datetime

BASE = os.path.expanduser("~/WS-TERMUX-LAB")
DATA = os.path.join(BASE, "data")
HISTORY = os.path.join(DATA, "wifi_cut_history.json")

os.makedirs(DATA, exist_ok=True)


def command(cmd):
    try:
        return subprocess.check_output(
            cmd, stderr=subprocess.DEVNULL, text=True
        ).strip()
    except Exception:
        return ""


def gateway():
    result = command(["ip", "route"])
    match = re.search(r"default via ([0-9.]+)", result)
    return match.group(1) if match else None


def local_ip():
    gw = gateway()
    if not gw:
        return None

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((gw, 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def history(action):
    try:
        try:
            with open(HISTORY) as f:
                data = json.load(f)
        except Exception:
            data = []

        data.append({
            "date": datetime.now().isoformat(timespec="seconds"),
            "action": action
        })

        with open(HISTORY, "w") as f:
            json.dump(data[-100:], f, indent=2)

    except Exception as e:
        print("Erro no histórico:", e)


def show_network():
    print("\n===== WS WIFI CUT =====")

    gw = gateway()
    ip = local_ip()

    print("Gateway:", gw or "Não identificado")
    print("IP local:", ip or "Não identificado")

    if gw:
        print("Painel provável:", f"http://{gw}")

        try:
            socket.create_connection((gw, 80), timeout=2).close()
            print("HTTP: porta 80 acessível")
        except Exception:
            print("HTTP: não confirmado")

        try:
            socket.create_connection((gw, 443), timeout=2).close()
            print("HTTPS: porta 443 acessível")
        except Exception:
            print("HTTPS: não confirmado")


def connected_devices():
    print("\n===== DISPOSITIVOS CONHECIDOS =====")

    result = command(["ip", "neigh"])

    if not result:
        print("Nenhum dispositivo identificado pelo cache ARP.")
        return

    for line in result.splitlines():
        print(line)


def open_router():
    gw = gateway()

    if not gw:
        print("Gateway não encontrado.")
        return

    url = f"http://{gw}"

    print("Abrindo painel:", url)
    history("Abertura do painel administrativo")

    try:
        os.system(f'termux-open-url "{url}"')
    except Exception:
        print("Acesse manualmente:", url)


def universal_limit():
    print("""
===== CONTROLE DE ACESSO =====

O bloqueio administrativo depende do fabricante
e das permissões disponíveis no roteador.

Este módulo não envia pacotes de desautenticação,
não interfere no sinal de rádio e não falsifica
identidade de dispositivos.

Para bloquear todos os clientes:
1. Abra o painel do roteador.
2. Entre como administrador.
3. Procure Wi-Fi / Controle de acesso.
4. Utilize a opção de bloqueio geral, se disponível.

""")

    open_router()


def show_history():
    print("\n===== HISTÓRICO =====")

    try:
        with open(HISTORY) as f:
            data = json.load(f)

        for item in data[-20:]:
            print(item["date"], "-", item["action"])

    except Exception:
        print("Histórico vazio.")


def menu():
    while True:
        print("""
================================
          WS WIFI CUT
================================

1. Informações da rede
2. Dispositivos conhecidos
3. Abrir painel do roteador
4. Controle administrativo geral
5. Histórico

0. Sair
""")

        op = input("WS CUT > ").strip()

        if op == "1":
            show_network()

        elif op == "2":
            connected_devices()

        elif op == "3":
            open_router()

        elif op == "4":
            universal_limit()

        elif op == "5":
            show_history()

        elif op == "0":
            print("WS WIFI CUT encerrado.")
            break

        else:
            print("Opção inválida.")

        input("\nENTER para continuar...")


if __name__ == "__main__":
    menu()
