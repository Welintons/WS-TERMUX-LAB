import json
import shutil
import subprocess
import getpass
from common import record

def main():
    print("\n========== WS STREAM INFO ==========")

    ffprobe = shutil.which("ffprobe")

    if not ffprobe:
        print("FFprobe não encontrado no PATH.")
        print("Instale/configure FFmpeg para usar esta função.")
        return

    print("Informe a URL RTSP completa.")
    print("A URL será solicitada sem aparecer na tela.")

    url = getpass.getpass("URL RTSP: ").strip()

    if not url.lower().startswith("rtsp://"):
        print("Endereço RTSP inválido.")
        return

    command = [
        ffprobe,
        "-v", "error",
        "-rtsp_transport", "tcp",
        "-show_entries",
        "stream=codec_name,codec_type,width,height,r_frame_rate",
        "-of", "json",
        url
    ]

    print("\nConsultando stream...")

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30
        )

        if result.returncode != 0:
            print("Falha ao consultar stream.")
            print(result.stderr[:1500])
            record("STREAM INFO", "Falha na consulta")
            return

        data = json.loads(result.stdout)
        streams = data.get("streams", [])

        if not streams:
            print("Nenhum stream identificado.")
        else:
            for index, stream in enumerate(streams, 1):
                print(f"\nSTREAM {index}")
                print("Tipo:", stream.get("codec_type", "N/D"))
                print("Codec:", stream.get("codec_name", "N/D"))

                if stream.get("width"):
                    print("Resolução:",
                          f"{stream.get('width')}x{stream.get('height')}")

                print("FPS:", stream.get("r_frame_rate", "N/D"))

        record("STREAM INFO", f"{len(streams)} streams identificados")

    except subprocess.TimeoutExpired:
        print("Tempo limite excedido.")
        record("STREAM INFO", "Timeout")
    except Exception as e:
        print("Erro:", e)
        record("STREAM INFO", f"Erro: {e}")

if __name__ == "__main__":
    main()
