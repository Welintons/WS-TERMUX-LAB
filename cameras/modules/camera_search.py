import socket
import ipaddress
import subprocess
from concurrent.futures import ThreadPoolExecutor
from common import add_camera, record

PORTS = (554, 8554)

def detect_network():
    try:
        output = subprocess.check_output(
            ["ip", "-o", "-f", "inet", "addr", "show"],
            text=True,
            stderr=subprocess.DEVNULL
        )

        for line in output.splitlines():
            parts = line.split()
            if len(parts) < 4 or parts[1] == "lo":
                continue

            interface = parts[1]
            address = parts[3]

            if address.startswith("127."):
                continue

            network = ipaddress.ip_interface(address).network

            # Limita a descoberta a no máximo uma rede /24.
            if network.num_addresses > 256:
                ip = address.split("/")[0]
                network = ipaddress.ip_network(ip + "/24", strict=False)

            return network
    except Exception:
        pass

    return None

def check_host(ip):
    found = []

    for port in PORTS:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.7)
            result = sock.connect_ex((str(ip), port))
            sock.close()

            if result == 0:
                found.append(port)
        except OSError:
            pass

    if found:
        return str(ip), found

    return None

def main():
    print("\n========== WS CAMERA SEARCH ==========")

    network = detect_network()

    if network:
        print("Rede detectada:", network)
        value = input("Usar esta rede? (S/n): ").strip().lower()

        if value == "n":
            network = None

    if network is None:
        value = input("Informe a rede CIDR (ex.: 192.168.1.0/24): ").strip()

        try:
            network = ipaddress.ip_network(value, strict=False)
        except ValueError:
            print("Rede inválida.")
            return

    if network.version != 4:
        print("Esta versão trabalha com redes IPv4.")
        return

    if network.num_addresses > 256:
        print("Rede muito grande. Informe uma faixa /24 ou menor.")
        return

    print("\nA busca verificará somente as portas RTSP 554 e 8554.")
    confirm = input("Iniciar descoberta? (s/N): ").strip().lower()

    if confirm != "s":
        return

    hosts = list(network.hosts())
    print(f"\nAnalisando {len(hosts)} endereços...")

    results = []

    with ThreadPoolExecutor(max_workers=48) as pool:
        for result in pool.map(check_host, hosts):
            if result:
                results.append(result)

    print("\n========== RESULTADOS ==========")

    if not results:
        print("Nenhum serviço RTSP encontrado nas portas verificadas.")
    else:
        for ip, ports in results:
            print(f"{ip} - portas RTSP: {', '.join(map(str, ports))}")

        save = input("\nCadastrar resultados? (s/N): ").strip().lower()

        if save == "s":
            for ip, ports in results:
                for port in ports:
                    ok, message = add_camera(
                        "Câmera descoberta", ip, port,
                        "Encontrada pela busca de rede"
                    )
                    print(ip, port, "-", message)

    record("BUSCA RTSP", f"{len(results)} dispositivos encontrados")

if __name__ == "__main__":
    main()
