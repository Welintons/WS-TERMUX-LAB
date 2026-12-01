from common import connect, add_camera, valid_ip, record

def listar():
    con = connect()
    rows = con.execute(
        "SELECT id, name, ip, port, notes FROM cameras ORDER BY id"
    ).fetchall()
    con.close()

    print("\n========== CÂMERAS CADASTRADAS ==========")

    if not rows:
        print("Nenhuma câmera cadastrada.")
    else:
        for row in rows:
            print(f"\n[{row[0]}] {row[1]}")
            print(f"IP: {row[2]}:{row[3]}")
            print(f"Observação: {row[4]}")

def cadastrar():
    print("\n========== NOVA CÂMERA ==========")

    name = input("Nome: ").strip()
    ip = input("IP: ").strip()

    if not name or not valid_ip(ip):
        print("Nome ou IP inválido.")
        return

    try:
        port = int(input("Porta RTSP [554]: ").strip() or "554")
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print("Porta inválida.")
        return

    notes = input("Observação: ").strip()

    ok, message = add_camera(name, ip, port, notes)
    print(message)

def editar():
    listar()
    try:
        camera_id = int(input("\nID da câmera: "))
    except ValueError:
        print("ID inválido.")
        return

    con = connect()
    row = con.execute(
        "SELECT name, ip, port, notes FROM cameras WHERE id=?",
        (camera_id,)
    ).fetchone()

    if not row:
        print("Câmera não encontrada.")
        con.close()
        return

    name = input(f"Nome [{row[0]}]: ").strip() or row[0]
    ip = input(f"IP [{row[1]}]: ").strip() or row[1]

    try:
        port = int(input(f"Porta [{row[2]}]: ").strip() or row[2])
        if not 1 <= port <= 65535 or not valid_ip(ip):
            raise ValueError
    except ValueError:
        print("IP ou porta inválidos.")
        con.close()
        return

    notes = input(f"Observação [{row[3]}]: ").strip() or row[3]

    try:
        con.execute(
            "UPDATE cameras SET name=?, ip=?, port=?, notes=? WHERE id=?",
            (name, ip, port, notes, camera_id)
        )
        con.commit()
        record("EDIÇÃO", f"{name} - {ip}:{port}")
        print("Câmera atualizada.")
    except Exception as e:
        print("Erro:", e)
    finally:
        con.close()

def remover():
    listar()
    try:
        camera_id = int(input("\nID para remover: "))
    except ValueError:
        print("ID inválido.")
        return

    confirm = input("Confirmar remoção? (s/N): ").strip().lower()

    if confirm != "s":
        return

    con = connect()
    row = con.execute(
        "SELECT name, ip FROM cameras WHERE id=?",
        (camera_id,)
    ).fetchone()

    if row:
        con.execute("DELETE FROM cameras WHERE id=?", (camera_id,))
        con.commit()
        record("REMOÇÃO", f"{row[0]} - {row[1]}")
        print("Câmera removida.")
    else:
        print("Câmera não encontrada.")

    con.close()

def main():
    while True:
        print("\n========== WS CAMERA MANAGER ==========")
        print("[1] Listar câmeras")
        print("[2] Cadastrar câmera")
        print("[3] Editar câmera")
        print("[4] Remover câmera")
        print("[0] Voltar")

        op = input("\nEscolha: ").strip()

        if op == "1":
            listar()
        elif op == "2":
            cadastrar()
        elif op == "3":
            editar()
        elif op == "4":
            remover()
        elif op == "0":
            break
        else:
            print("Opção inválida.")

        if op != "0":
            input("\nENTER para continuar...")

if __name__ == "__main__":
    main()
