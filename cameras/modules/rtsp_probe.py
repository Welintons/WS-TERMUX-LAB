import socket
from common import valid_ip, record

def probe(ip, port):
    if not valid_ip(ip):
        print("IP inválido.")
        return

    try:
        port = int(port)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print("Porta inválida.")
        return

    print(f"\nTestando {ip}:{port}...")

    try:
        sock = socket.create_connection((ip, port), timeout=4)
        sock.settimeout(4)

        request = (
            f"OPTIONS rtsp://{ip}:{port}/ RTSP/1.0\r\n"
            "CSeq: 1\r\n"
            "User-Agent: WS-Cameras\r\n\r\n"
        )

        sock.sendall(request.encode())
        response = sock.recv(2048).decode(errors="replace")
        sock.close()

        first_line = response.splitlines()[0] if response else ""

        print("TCP: Conectado")
        print("Resposta:", first_line or "Sem resposta RTSP")

        if "RTSP/" in first_line:
            print("Resultado: Serviço RTSP respondeu.")
        else:
            print("Resultado: Porta aberta, mas sem confirmação RTSP.")

        record("RTSP PROBE", f"{ip}:{port} - {first_line}")

    except OSError as e:
        print("Falha de conexão:", e)
        record("RTSP PROBE", f"{ip}:{port} - Falha: {e}")

def main():
    print("\n========== WS RTSP PROBE ==========")
    ip = input("IP da câmera: ").strip()
    port = input("Porta [554]: ").strip() or "554"
    probe(ip, port)

if __name__ == "__main__":
    main()
