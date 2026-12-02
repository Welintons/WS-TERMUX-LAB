
#!/usr/bin/env python3
import requests
import re
import json
from urllib.parse import urlparse, parse_qs
from datetime import datetime

HEADERS = {
    "User-Agent": "WS-Termux-Lab/1.0 (Authorized Security Audit)",
    "Accept": "text/html,application/xhtml+xml"
}

SQL_ERRORS = [
    r"SQL syntax.*MySQL",
    r"mysql_fetch",
    r"Unclosed quotation mark",
    r"Microsoft OLE DB Provider for SQL Server",
    r"PostgreSQL.*ERROR",
    r"SQLite/JDBCDriver",
    r"SQLSTATE",
    r"ORA-\d{5}"
]

def analyze(url):
    print("\n" + "=" * 55)
    print("ANALISANDO:", url)
    print("=" * 55)

    result = {
        "url": url,
        "date": datetime.now().isoformat(),
        "findings": []
    }

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=12,
            allow_redirects=True
        )

        headers = response.headers
        body = response.text

        print("[+] HTTP:", response.status_code)
        print("[+] URL final:", response.url)

        server = headers.get("Server", "Não informado")
        print("[+] Servidor:", server)

        cloudflare = (
            "cloudflare" in server.lower()
            or "cf-ray" in headers
        )

        print("[+] Cloudflare:", "SIM" if cloudflare else "NÃO IDENTIFICADO")

        result["http_status"] = response.status_code
        result["cloudflare"] = cloudflare
        result["server"] = server

        security_headers = [
            "Content-Security-Policy",
            "Strict-Transport-Security",
            "X-Content-Type-Options",
            "X-Frame-Options"
        ]

        print("\n[ CABEÇALHOS DE SEGURANÇA ]")

        for header in security_headers:
            status = "PRESENTE" if header in headers else "AUSENTE"
            print(f"{header}: {status}")

        parsed = urlparse(url)
        params = parse_qs(parsed.query)

        print("\n[ PARÂMETROS URL ]")

        if params:
            for key in params:
                print("-", key)
        else:
            print("Nenhum parâmetro encontrado.")

        print("\n[ FORMULÁRIOS ]")

        forms = re.findall(
            r"<form\b[^>]*>",
            body,
            re.IGNORECASE
        )

        print("Formulários encontrados:", len(forms))

        result["forms"] = len(forms)
        result["parameters"] = list(params.keys())

        print("\n[ INDÍCIOS SQL ]")

        found = []

        for pattern in SQL_ERRORS:
            if re.search(pattern, body, re.IGNORECASE):
                found.append(pattern)

        if found:
            print("[!] Mensagens compatíveis com erros SQL:")
            for item in found:
                print("-", item)
            result["findings"] = found
        else:
            print("Nenhuma mensagem de erro SQL conhecida encontrada.")

        if cloudflare:
            print("[i] Proteção Cloudflare identificada.")
            result["findings"].append("Cloudflare identificado")

    except requests.RequestException as error:
        print("[ERRO]", error)
        result["error"] = str(error)

    return result


def main():
    print("""
=========================================
       WS TERMUX LAB - URL AUDIT
=========================================
    """)

    results = []

    while True:
        url = input("\nDigite uma URL (ou SAIR): ").strip()

        if url.upper() == "SAIR":
            break

        if not url.startswith(("http://", "https://")):
            print("[!] Informe uma URL HTTP ou HTTPS válida.")
            continue

        results.append(analyze(url))

    filename = "ws_url_audit.json"

    with open(filename, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=4, ensure_ascii=False)

    print("\n[+] Relatório salvo em:", filename)


if __name__ == "__main__":
    main()
