from common import connect

def main():
    print("\n========== WS CAMERA HISTORY ==========")

    con = connect()
    rows = con.execute(
        "SELECT date, action, result FROM history ORDER BY id DESC LIMIT 50"
    ).fetchall()
    con.close()

    if not rows:
        print("Nenhuma operação registrada.")
        return

    for date, action, result in rows:
        print("\n" + date)
        print(action)
        print(result)
        print("-" * 35)

if __name__ == "__main__":
    main()
