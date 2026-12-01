#!/data/data/com.termux/files/usr/bin/bash

BASE="$HOME/WS-TERMUX-LAB"
MODULES="$BASE/cameras/modules"

if command -v python >/dev/null 2>&1; then
    PYTHON="python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
else
    echo "Python não encontrado."
    exit 1
fi

run_module() {
    clear
    "$PYTHON" "$MODULES/$1"
    echo
    read -r -p "ENTER para voltar ao menu..."
}

while true; do
    clear

    echo "======================================"
    echo "           WS CAMERAS"
    echo "       GERENCIAMENTO RTSP"
    echo "======================================"
    echo
    echo "[1] Gerenciar câmeras"
    echo "[2] Buscar câmeras RTSP na rede"
    echo "[3] Testar conexão RTSP"
    echo "[4] Informações do stream"
    echo "[5] Histórico"
    echo "[0] Voltar ao WS CENTER"
    echo

    read -r -p "WS CAMERAS > " OP

    case "$OP" in
        1) run_module camera_manager.py ;;
        2) run_module camera_search.py ;;
        3) run_module rtsp_probe.py ;;
        4) run_module stream_info.py ;;
        5) run_module history.py ;;
        0) exit 0 ;;
        *)
            echo "Opção inválida."
            sleep 1
            ;;
    esac
done
