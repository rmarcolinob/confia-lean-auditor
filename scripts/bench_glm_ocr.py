"""Mede o tempo de leitura do GLM-OCR nesta máquina, página por página.

Usa o mesmo preparo de imagem e o mesmo pedido ao Ollama que o serviço de upload
(`uploads/images.py` e `recognition/glm_ocr.py`), então o número vale para a aplicação.
O Ollama devolve os tempos internos de cada chamada; o script separa:

- carga: o modelo entrando na memória (só na primeira chamada depois de subir o Ollama);
- imagem: o modelo lendo a página (o total, menos a carga e a escrita);
- texto: o modelo escrevendo a transcrição (tokens de saída).

O aquecimento usa uma imagem em branco: carrega o modelo e fica fora das estatísticas.

Cuidado que o script trata: o Ollama guarda a última imagem lida. Repetir a mesma página
em seguida pula a leitura da imagem e mede só a escrita, o que esconde a maior parte do
tempo numa máquina sem GPU. Por isso as rodadas passam por todas as páginas em sequência
(a página anterior é sempre outra) e, num arquivo de uma página só, uma imagem em branco
entra entre as rodadas. A coluna "imagem s" tem de ser maior que zero.

Para comparar duas máquinas, rode o mesmo arquivo nas duas e compare as linhas "mediana".

    pip install -e '.[ocr]'
    python scripts/bench_glm_ocr.py prova.pdf                 # 3 rodadas por página
    python scripts/bench_glm_ocr.py folha.png --runs 5 --json resultado.json
"""
from __future__ import annotations

import argparse
import base64
import json
import platform
import statistics
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from confia_lean_auditor.recognition.glm_ocr import DEFAULT_MODEL, MAX_OUTPUT_TOKENS, PROMPT  # noqa: E402
from confia_lean_auditor.uploads.images import MAX_PAGES, prepare_pages  # noqa: E402

NS = 1e9


def call(url: str, model: str, png: bytes, timeout: float) -> dict:
    body = json.dumps({
        "model": model, "prompt": PROMPT, "images": [base64.b64encode(png).decode()], "stream": False,
        "options": {"temperature": 0, "num_ctx": 16384, "num_predict": MAX_OUTPUT_TOKENS},
    }).encode()
    request = urllib.request.Request(f"{url}/api/generate", data=body, headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    data["wall_s"] = time.perf_counter() - started
    return data


def get(url: str, path: str) -> dict:
    try:
        with urllib.request.urlopen(f"{url}{path}", timeout=10) as response:
            return json.load(response)
    except OSError:
        return {}


def pages_of(path: Path) -> list[bytes]:
    """Páginas em PNG de até 1600 px, como o serviço envia. O preparo aceita 3 páginas por vez."""
    data = path.read_bytes()
    if not data.startswith(b"%PDF-"):
        return [page.png for page in prepare_pages([data])]
    import io

    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(data)
    try:
        out = []
        for index in range(len(document)):
            page = document[index]
            width, height = page.get_size()
            image = page.render(scale=1600 / max(width, height)).to_pil().convert("RGB")
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            out += [p.png for p in prepare_pages([buffer.getvalue()])]
        return out
    finally:
        document.close()


def blank_png() -> bytes:
    """Página em branco: aquece o modelo e tira a página anterior da memória do Ollama."""
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (640, 896), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mede o tempo de leitura do GLM-OCR, página por página.")
    parser.add_argument("file", type=Path, help="PDF, PNG ou JPEG")
    parser.add_argument("--url", default="http://127.0.0.1:11434", help="base do Ollama")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--runs", type=int, default=3, help="rodadas medidas por página (fora o aquecimento)")
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--json", type=Path, help="grava as medidas neste arquivo")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs precisa ser 1 ou mais")
    assert MAX_PAGES >= 1

    pages = pages_of(args.file)
    print(f"{args.file.name}: {len(pages)} páginas · {platform.system()} {platform.machine()} · {platform.processor() or platform.platform()}")
    blank = blank_png()
    warm = call(args.url, args.model, blank, args.timeout)
    print(f"aquecimento: {warm['wall_s']:.1f} s (carga do modelo: {warm.get('load_duration', 0) / NS:.1f} s)")
    running = (get(args.url, "/api/ps").get("models") or [{}])[0]
    vram, size = running.get("size_vram", 0), running.get("size", 0)
    where = "não informado" if not size else f"{round(100 * vram / size)}% na GPU ({vram / 2**30:.1f} GiB)"
    print(f"Ollama {get(args.url, '/api/version').get('version', '?')} · modelo {args.model} · {where}\n")

    # Rodadas em sequência pelas páginas: nenhuma leitura reaproveita a imagem da leitura anterior.
    measured: list[list[dict]] = [[] for _ in pages]
    for _ in range(args.runs):
        for index, png in enumerate(pages):
            if len(pages) == 1:
                call(args.url, args.model, blank, args.timeout)
            measured[index].append(call(args.url, args.model, png, args.timeout))

    rows = []
    print(f"{'página':>6} {'total s':>8} {'imagem s':>9} {'texto s':>8} {'tokens':>7} {'tok/s':>7}")
    for number, runs in enumerate(measured, start=1):
        row = {
            "page": number,
            "total_s": statistics.median(r["total_duration"] / NS for r in runs),
            # O Ollama não separa a leitura da imagem: é o que sobra do total sem a carga e sem a escrita.
            "image_s": statistics.median(
                max(0.0, (r["total_duration"] - r.get("load_duration", 0) - r.get("eval_duration", 0)) / NS) for r in runs),
            "text_s": statistics.median(r.get("eval_duration", 0) / NS for r in runs),
            "tokens": int(statistics.median(r.get("eval_count", 0) for r in runs)),
            "truncated": any(r.get("done_reason") == "length" for r in runs),
            "runs_total_s": [round(r["total_duration"] / NS, 2) for r in runs],
        }
        row["tokens_per_s"] = row["tokens"] / row["text_s"] if row["text_s"] else 0.0
        rows.append(row)
        print(f"{number:>6} {row['total_s']:>8.2f} {row['image_s']:>9.2f} {row['text_s']:>8.2f} {row['tokens']:>7} "
              f"{row['tokens_per_s']:>7.1f}{'  (cortada no limite de saída)' if row['truncated'] else ''}")

    totals = [r["total_s"] for r in rows]
    tokens, text = sum(r["tokens"] for r in rows), sum(r["text_s"] for r in rows)
    summary = {"pages": len(rows), "median_page_s": statistics.median(totals), "min_page_s": min(totals),
               "max_page_s": max(totals), "sum_s": sum(totals), "tokens_per_s": tokens / text if text else 0.0}
    print(f"\nmediana por página: {summary['median_page_s']:.2f} s · menor {summary['min_page_s']:.2f} s · "
          f"maior {summary['max_page_s']:.2f} s")
    print(f"prova inteira ({len(rows)} páginas, uma por vez): {summary['sum_s']:.1f} s · "
          f"{summary['tokens_per_s']:.1f} tokens/s na escrita")
    if args.json:
        args.json.write_text(json.dumps({
            "file": args.file.name, "machine": f"{platform.system()} {platform.machine()}", "model": args.model,
            "processor": where, "warmup_s": round(warm["wall_s"], 2), "runs": args.runs, "summary": summary, "pages": rows,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"medidas gravadas em {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
