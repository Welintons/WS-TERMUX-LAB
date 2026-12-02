
#!/usr/bin/env python3

import os
import re
import ssl
import json
import socket
import requests

from datetime import datetime
from urllib.parse import urlparse, urljoin
from html.parser import HTMLParser

# ==========================================
# WS WEB SECURITY LAB 1.0
# ==========================================

VERSION = "1.0"
TIMEOUT = 12
MAX_HTML = 2_000_000

HEADERS = {
    "User-Agent": "WS-Web-Security-Lab/1.0",
    "Accept": "text/html,application/xhtml+xml"
}

REPORT_DIR = "reports"

SQL_ERRORS = [
    r"SQL syntax.*MySQL",
    r"mysql_fetch",
    r"Unclosed quotation mark",
    r"Microsoft OLE DB Provider",
    r"PostgreSQL.*ERROR",
    r"SQLite/JDBCDriver",
    r"SQLSTATE",
    r"ORA-\d{5}",
    r"SQL syntax error"
]

SECURITY_HEADERS = {
    "Content-Security-Policy": "Proteção contra conteúdo não autorizado",
    "Strict-Transport-Security": "Força conexões HTTPS",
    "X-Content-Type-Options": "Proteção contra MIME sniffing",
    "X-Frame-Options": "Proteção contra clickjacking",
    "Referrer-Policy": "Controle de informações de referência",
    "Permissions-Policy": "Controle de recursos do navegador"
}


def banner():
    os.system("clear")
    print("=" * 52)
    print("          WS WEB SECURITY LAB")
    print("                  v" + VERSION)
    print("=" * 52)
    print(" Auditoria web | Termux | Python")
    print("=" * 52)


def normalize_url(url):
    url = url.strip()

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urlparse(url)

    if not parsed.hostname:
        raise ValueError("URL inválida")

    return url


def save_report(data):
    os.makedirs(REPORT_DIR, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"audit_{timestamp}"

    json_path = os.path.join(
        REPORT_DIR, filename + ".json"
    )

    txt_path = os.path.join(
        REPORT_DIR, filename + ".txt"
    )

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("WS WEB SECURITY LAB\n")
        f.write("=" * 52 + "\n")

        f.write(f"URL: {data['url']}\n")
        f.write(f"Data: {data['date']}\n\n")

        f.write("HTTP\n")
        f.write("-" * 52 + "\n")
        f.write(str(data.get("http", {})) + "\n\n")

        f.write("DNS\n")
        f.write("-" * 52 + "\n")
        f.write(str(data.get("dns", {})) + "\n\n")

        f.write("TECNOLOGIAS\n")
        f.write("-" * 52 + "\n")
        f.write(str(data.get("technologies", [])) + "\n\n")

        f.write("FORMULARIOS\n")
        f.write("-" * 52 + "\n")
        f.write(json.dumps(
            data.get("forms", []),
            indent=2,
            ensure_ascii=False
        ))

        f.write("\n\nCOOKIES\n")
        f.write("-" * 52 + "\n")
        f.write(json.dumps(
            data.get("cookies", []),
            indent=2,
            ensure_ascii=False
        ))

        f.write("\n\nSEGURANCA\n")
        f.write("-" * 52 + "\n")
        f.write(json.dumps(
            data.get("security", {}),
            indent=2,
            ensure_ascii=False
        ))

        f.write("\n\nSQL PASSIVO\n")
        f.write("-" * 52 + "\n")
        f.write(str(data.get("sql_indicators", [])))

    print("\n[+] Relatórios gerados:")
    print(json_path)
    print(txt_path)


# ==========================================
# FORM PARSER
# ==========================================

class FormParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.forms = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag.lower() == "form":
            self.current = {
                "method": attrs.get("method", "GET").upper(),
                "action": attrs.get("action", ""),
                "enctype": attrs.get("enctype", ""),
                "fields": []
            }

        elif self.current is not None:

            if tag.lower() == "input":
                self.current["fields"].append({
                    "tag": "input",
                    "type": attrs.get("type", "text"),
                    "name": attrs.get("name"),
                    "required": "required" in attrs,
                    "hidden": attrs.get("type") == "hidden"
                })

            elif tag.lower() == "textarea":
                self.current["fields"].append({
                    "tag": "textarea",
                    "name": attrs.get("name"),
                    "required": "required" in attrs
                })

            elif tag.lower() == "select":
                self.current["fields"].append({
                    "tag": "select",
                    "name": attrs.get("name"),
                    "required": "required" in attrs
                })

    def handle_endtag(self, tag):

        if tag.lower() == "form" and self.current:
            self.forms.append(self.current)
            self.current = None


# ==========================================
# DNS
# ==========================================

def analyze_dns(host):

    result = {
        "hostname": host,
        "addresses": []
    }

    try:
        addresses = socket.getaddrinfo(
            host, None, proto=socket.IPPROTO_TCP
        )

        result["addresses"] = sorted(set(
            item[4][0] for item in addresses
        ))

    except socket.gaierror as e:
        result["error"] = str(e)

    return result


# ==========================================
# SSL/TLS
# ==========================================

def analyze_ssl(host, port=443):

    result = {}

    try:
        context = ssl.create_default_context()

        with socket.create_connection(
            (host, port), timeout=TIMEOUT
        ) as sock:

            with context.wrap_socket(
                sock, server_hostname=host
            ) as secure:

                cert = secure.getpeercert()

                result = {
                    "tls_version": secure.version(),
                    "cipher": secure.cipher()[0],
                    "certificate_subject": str(
                        cert.get("subject", "")
                    ),
                    "issuer": str(cert.get("issuer", "")),
                    "valid_from": cert.get("notBefore"),
                    "valid_until": cert.get("notAfter"),
                    "verification": "VALID"
                }

    except Exception as e:
        result["error"] = str(e)

    return result


# ==========================================
# TECHNOLOGY FINGERPRINT
# ==========================================

def identify_technologies(response, body):

    found = []

    headers = response.headers

    server = headers.get("Server", "")

    if server:
        found.append("Servidor: " + server)

    powered = headers.get("X-Powered-By")

    if powered:
        found.append("Tecnologia: " + powered)

    signatures = {
        "WordPress": [r"wp-content", r"wp-includes"],
        "Drupal": [r"drupal-settings-json"],
        "Joomla": [r"content=\"Joomla"],
        "React": [r"react-root", r"react-dom"],
        "Next.js": [r"__NEXT_DATA__", r"/_next/"],
        "Angular": [r"ng-version="],
        "Vue.js": [r"vue\.js", r"__VUE__"],
        "Bootstrap": [r"bootstrap\.min\.css"],
        "jQuery": [r"jquery.*\.js"]
    }

    for technology, patterns in signatures.items():

        for pattern in patterns:

            if re.search(pattern, body, re.I):
                found.append(technology)
                break

    if "cf-ray" in headers or "cloudflare" in server.lower():
        found.append("Cloudflare identificado")

    if "via" in headers:
        found.append("Proxy/CDN: " + headers["via"])

    return sorted(set(found))


# ==========================================
# FORMS
# ==========================================

def analyze_forms(body, base_url):

    parser = FormParser()

    parser.feed(body)

    results = []

    for form in parser.forms:

        action = urljoin(
            base_url,
            form["action"] or base_url
        )

        fields = form["fields"]

        result = {
            "method": form["method"],
            "action": action,
            "enctype": form["enctype"],
            "fields": fields,
            "field_count": len(fields),
            "password_fields": sum(
                1 for f in fields
                if f.get("type") == "password"
            ),
            "hidden_fields": sum(
                1 for f in fields
                if f.get("hidden")
            )
        }

        results.append(result)

    return results


# ==========================================
# COOKIES
# ==========================================

def analyze_cookies(response):

    results = []

    for cookie in response.cookies:

        results.append({
            "name": cookie.name,
            "domain": cookie.domain,
            "secure": cookie.secure,
            "httponly": bool(
                cookie.has_nonstandard_attr("HttpOnly")
            ),
            "samesite": cookie.get_nonstandard_attr(
                "SameSite"
            )
        })

    return results


# ==========================================
# SECURITY HEADERS
# ==========================================

def analyze_security(response):

    results = {}

    for header, description in SECURITY_HEADERS.items():

        value = response.headers.get(header)

        results[header] = {
            "present": bool(value),
            "value": value,
            "description": description
        }

    return results


# ==========================================
# PASSIVE SQL INDICATORS
# ==========================================

def analyze_sql_errors(body):

    found = []

    for pattern in SQL_ERRORS:

        if re.search(pattern, body, re.I):
            found.append(pattern)

    return found


# ==========================================
# MAIN AUDIT
# ==========================================

def audit_url(url):

    url = normalize_url(url)
    parsed = urlparse(url)
    host = parsed.hostname

    print("\n[+] Iniciando auditoria passiva...")
    print("[+] Alvo:", url)

    report = {
        "tool": "WS WEB SECURITY LAB",
        "version": VERSION,
        "date": datetime.now().isoformat(),
        "url": url,
        "dns": {},
        "ssl": {},
        "http": {},
        "technologies": [],
        "forms": [],
        "cookies": [],
        "security": {},
        "sql_indicators": []
    }

    print("\n[1] DNS")
    report["dns"] = analyze_dns(host)
    print(report["dns"])

    print("\n[2] SSL/TLS")

    if parsed.scheme == "https":
        report["ssl"] = analyze_ssl(
            host, parsed.port or 443
        )
    else:
        report["ssl"] = {
            "status": "HTTP sem TLS"
        }

    print(report["ssl"])

    print("\n[3] HTTP")

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=TIMEOUT,
            allow_redirects=True,
            stream=True
        )

        content = bytearray()

        for chunk in response.iter_content(16384):

            if not chunk:
                continue

            remaining = MAX_HTML - len(content)

            if remaining <= 0:
                break

            content.extend(chunk[:remaining])

            if len(content) >= MAX_HTML:
                break

        body = bytes(content).decode(
            response.encoding or "utf-8",
            errors="replace"
        )

        report["http"] = {
            "status": response.status_code,
            "final_url": response.url,
            "redirects": [
                r.status_code for r in response.history
            ],
            "server": response.headers.get("Server"),
            "content_type": response.headers.get(
                "Content-Type"
            ),
            "bytes_analyzed": len(content)
        }

        print("Status:", response.status_code)
        print("URL final:", response.url)

        print("\n[4] TECNOLOGIAS")

        report["technologies"] = identify_technologies(
            response, body
        )

        for tech in report["technologies"]:
            print("-", tech)

        print("\n[5] FORMULÁRIOS")

        report["forms"] = analyze_forms(
            body, response.url
        )

        print("Encontrados:", len(report["forms"]))

        for index, form in enumerate(
            report["forms"], 1
        ):
            print(f"\nFormulário {index}")
            print("Método:", form["method"])
            print("Destino:", form["action"])
            print("Campos:", form["field_count"])

            for field in form["fields"]:
                print(
                    "  -",
                    field["tag"],
                    field.get("name"),
                    field.get("type", "")
                )

        print("\n[6] COOKIES")

        report["cookies"] = analyze_cookies(response)

        for cookie in report["cookies"]:
            print(
                cookie["name"],
                "| Secure:", cookie["secure"],
                "| HttpOnly:", cookie["httponly"],
                "| SameSite:", cookie["samesite"]
            )

        print("\n[7] CABEÇALHOS")

        report["security"] = analyze_security(response)

        for name, data in report["security"].items():
            status = (
                "PRESENTE" if data["present"]
                else "AUSENTE"
            )
            print(name, ":", status)

        print("\n[8] SQL PASSIVO")

        report["sql_indicators"] = analyze_sql_errors(
            body
        )

        if report["sql_indicators"]:
            print("[!] Indícios de erros SQL:")
            for item in report["sql_indicators"]:
                print("-", item)
        else:
            print("Nenhum erro SQL conhecido identificado.")

        response.close()

    except requests.RequestException as error:

        print("[ERRO HTTP]", error)
        report["http"]["error"] = str(error)

    save_report(report)

    print("\n[+] Auditoria finalizada.")


# ==========================================
# MENU
# ==========================================

def main():

    while True:

        banner()

        print("""
 [1] Auditoria completa de URL
 [2] Consultar relatórios anteriores
 [3] Sobre o laboratório
 [0] Sair
        """)

        option = input("WS-LAB > ").strip()

        if option == "1":

            url = input(
                "\nDigite a URL autorizada: "
            ).strip()

            try:
                audit_url(url)

            except ValueError as error:
                print("[ERRO]", error)

            input("\nPressione ENTER para continuar...")

        elif option == "2":

            os.makedirs(REPORT_DIR, exist_ok=True)

            files = sorted(
                os.listdir(REPORT_DIR),
                reverse=True
            )

            print("\nRELATÓRIOS DISPONÍVEIS")

            if not files:
                print("Nenhum relatório encontrado.")

            for file in files:
                print("-", file)

            input("\nENTER para voltar...")

        elif option == "3":

            print("""
WS WEB SECURITY LAB
Versão: 1.0

Ferramenta de auditoria passiva.

Não realiza:
- Força bruta
- Exploração SQL
- Tentativas de login
- Envio de formulários
- Alterações no servidor

Use somente em sistemas próprios
ou com autorização para análise.
            """)

            input("\nENTER para voltar...")

        elif option == "0":
            print("\nEncerrando WS LAB...")
            break

        else:
            print("\nOpção inválida.")
            input("ENTER para continuar...")


if __name__ == "__main__":
    main()
