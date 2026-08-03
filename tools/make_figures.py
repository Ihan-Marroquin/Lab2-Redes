#!/usr/bin/env python3
import csv
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
COLORS = {"hamming": "#2f6f4e", "crc32": "#c98216"}
LABELS = {"hamming": "Hamming (12,8)", "crc32": "CRC-32"}


def font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        path = Path("C:/Windows/Fonts/consola.ttf")
    elif bold:
        path = Path("C:/Windows/Fonts/arialbd.ttf")
    else:
        path = Path("C:/Windows/Fonts/arial.ttf")
    if not path.exists():
        return ImageFont.load_default()
    return ImageFont.truetype(str(path), size)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def base_chart(title: str, x_label: str, y_label: str, y_max: float, y_step: float):
    image = Image.new("RGB", (1400, 760), "white")
    draw = ImageDraw.Draw(image)
    left, top, right, bottom = 160, 105, 1340, 625
    draw.text((700, 35), title, font=font(34, bold=True), fill="#202020", anchor="ma")
    draw.line((left, top, left, bottom), fill="#303030", width=3)
    draw.line((left, bottom, right, bottom), fill="#303030", width=3)

    value = 0.0
    while value <= y_max + 1e-9:
        y = bottom - (value / y_max) * (bottom - top)
        draw.line((left, y, right, y), fill="#dddddd", width=1)
        label = f"{value:g}"
        draw.text((left - 18, y), label, font=font(22), fill="#404040", anchor="rm")
        value += y_step

    draw.text(((left + right) / 2, 705), x_label, font=font(25), fill="#303030", anchor="mm")
    y_image = Image.new("RGBA", (420, 60), (255, 255, 255, 0))
    y_draw = ImageDraw.Draw(y_image)
    y_draw.text((210, 30), y_label, font=font(25), fill="#303030", anchor="mm")
    y_image = y_image.rotate(90, expand=True)
    image.paste(y_image, (28, 190), y_image)
    return image, draw, (left, top, right, bottom)


def legend(draw: ImageDraw.ImageDraw, items: list[tuple[str, str]], origin=(930, 120)) -> None:
    x, y = origin
    for label, color in items:
        draw.line((x, y + 13, x + 44, y + 13), fill=color, width=6)
        draw.ellipse((x + 17, y + 5, x + 31, y + 19), fill=color)
        draw.text((x + 58, y + 13), label, font=font(21), fill="#303030", anchor="lm")
        y += 38


def save_overhead(rows: list[dict[str, str]]) -> None:
    image, draw, (left, top, right, bottom) = base_chart(
        "Información adicional por algoritmo",
        "Longitud del mensaje (bytes)",
        "Overhead (%)",
        400,
        50,
    )
    sizes = [1, 8, 32, 128]
    x_positions = [left + index * (right - left) / (len(sizes) - 1) for index in range(len(sizes))]
    for x, size in zip(x_positions, sizes):
        draw.line((x, bottom, x, bottom + 10), fill="#303030", width=2)
        draw.text((x, bottom + 24), str(size), font=font(22), fill="#303030", anchor="ma")

    for algorithm in ("hamming", "crc32"):
        subset = [row for row in rows if row["algorithm"] == algorithm and float(row["error_rate"]) == 0]
        values = [float(row["overhead_percent"]) for row in subset]
        points = [(x, bottom - value / 400 * (bottom - top)) for x, value in zip(x_positions, values)]
        draw.line(points, fill=COLORS[algorithm], width=6, joint="curve")
        for x, y in points:
            draw.ellipse((x - 8, y - 8, x + 8, y + 8), fill=COLORS[algorithm])
    legend(draw, [(LABELS[key], COLORS[key]) for key in ("hamming", "crc32")])
    image.save(FIGURES / "overhead.png")


def save_effectiveness(rows: list[dict[str, str]]) -> None:
    image, draw, (left, top, right, bottom) = base_chart(
        "Entregas correctas en mensajes de 32 bytes",
        "Probabilidad de error por bit (%)",
        "Entregas correctas (%)",
        100,
        20,
    )
    rates = [0, 0.1, 0.5, 1, 2, 5]
    x_positions = [left + index * (right - left) / (len(rates) - 1) for index in range(len(rates))]
    for x, rate in zip(x_positions, rates):
        draw.line((x, bottom, x, bottom + 10), fill="#303030", width=2)
        draw.text((x, bottom + 24), f"{rate:g}", font=font(22), fill="#303030", anchor="ma")

    for algorithm in ("hamming", "crc32"):
        subset = [row for row in rows if row["algorithm"] == algorithm and int(row["message_bytes"]) == 32]
        values = [float(row["correct_delivery_percent"]) for row in subset]
        points = [(x, bottom - value / 100 * (bottom - top)) for x, value in zip(x_positions, values)]
        draw.line(points, fill=COLORS[algorithm], width=6, joint="curve")
        for x, y in points:
            draw.ellipse((x - 8, y - 8, x + 8, y + 8), fill=COLORS[algorithm])
    legend(draw, [(LABELS[key], COLORS[key]) for key in ("hamming", "crc32")])
    draw.text((700, 664), "400 pruebas por punto; semilla 23108", font=font(18), fill="#666666", anchor="ma")
    image.save(FIGURES / "effectiveness_32_bytes.png")


def save_outcomes(rows: list[dict[str, str]]) -> None:
    image, draw, (left, top, right, bottom) = base_chart(
        "Resultado con BER de 1% y mensajes de 32 bytes",
        "Algoritmo",
        "Resultados (%)",
        100,
        20,
    )
    selected = [row for row in rows if int(row["message_bytes"]) == 32 and float(row["error_rate"]) == 0.01]
    x_centers = [500, 1000]
    bar_width = 240
    palette = [("Entrega correcta", "#2f6f4e"), ("Trama descartada", "#c98216"), ("Corrupción no advertida", "#9f3636")]
    keys = ["correct_delivery_percent", "rejected_percent", "silent_corruption_percent"]

    for center, row in zip(x_centers, selected):
        current_bottom = bottom
        for key, (_, color) in zip(keys, palette):
            value = float(row[key])
            height = value / 100 * (bottom - top)
            draw.rectangle((center - bar_width / 2, current_bottom - height, center + bar_width / 2, current_bottom), fill=color)
            if value >= 7:
                draw.text((center, current_bottom - height / 2), f"{value:.1f}%", font=font(21, bold=True), fill="white", anchor="mm")
            current_bottom -= height
        draw.text((center, bottom + 24), LABELS[row["algorithm"]], font=font(23), fill="#303030", anchor="ma")

    legend(draw, palette, origin=(800, 120))
    image.save(FIGURES / "outcomes_ber_1.png")


def draw_arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color="#4f5a53", width=4) -> None:
    draw.line((*start, *end), fill=color, width=width)
    x, y = end
    if end[1] > start[1]:
        draw.polygon([(x, y), (x - 8, y - 14), (x + 8, y - 14)], fill=color)
    elif end[0] > start[0]:
        draw.polygon([(x, y), (x - 14, y - 8), (x - 14, y + 8)], fill=color)


def save_architecture() -> None:
    image = Image.new("RGB", (1600, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.text((800, 34), "Arquitectura por capas", font=font(38, bold=True), fill="#202020", anchor="ma")
    columns = [
        (
            120,
            "EMISOR - Node.js",
            [
                ("Aplicación", "solicitar mensaje y algoritmo", "#edf3ef"),
                ("Presentación", "codificar cada carácter en ASCII", "#edf3ef"),
                ("Enlace", "calcular Hamming (12,8) o CRC-32", "#f8efe2"),
                ("Transmisión", "enviar la trama por socket TCP", "#edf3ef"),
            ],
        ),
        (
            950,
            "RECEPTOR - Python",
            [
                ("Aplicación", "mostrar mensaje o aviso de error", "#edf3ef"),
                ("Presentación", "decodificar ASCII si la trama es válida", "#edf3ef"),
                ("Enlace", "verificar CRC o corregir Hamming", "#f8efe2"),
                ("Transmisión", "recibir la trama por socket TCP", "#edf3ef"),
            ],
        ),
    ]
    y_values = [150, 300, 450, 690]
    width, height = 530, 100

    for x, title, layers in columns:
        draw.text((x + width / 2, 105), title, font=font(27, bold=True), fill="#303030", anchor="mm")
        for (layer, detail, fill), y in zip(layers, y_values):
            draw.rounded_rectangle((x, y, x + width, y + height), radius=15, fill=fill, outline="#69756e", width=3)
            draw.text((x + 20, y + 31), layer, font=font(23, bold=True), fill="#252525", anchor="lm")
            draw.text((x + 20, y + 70), detail, font=font(18), fill="#444444", anchor="lm")
        draw_arrow(draw, (x + width // 2, 250), (x + width // 2, 300))
        draw_arrow(draw, (x + width // 2, 400), (x + width // 2, 450))

    draw.rounded_rectangle((120, 580, 650, 660), radius=15, fill="#f3e5e5", outline="#9f5252", width=3)
    draw.text((140, 607), "Ruido", font=font(23, bold=True), fill="#252525", anchor="lm")
    draw.text((140, 638), "flip por probabilidad o posición", font=font(18), fill="#444444", anchor="lm")
    draw_arrow(draw, (385, 550), (385, 580), color="#9f5252")
    draw_arrow(draw, (385, 660), (385, 690), color="#9f5252")
    draw_arrow(draw, (650, 740), (950, 740), color="#2f6f4e", width=6)
    draw.text((800, 710), "JSON delimitado por salto de línea", font=font(19, bold=True), fill="#2f6f4e", anchor="mm")
    image.save(FIGURES / "architecture.png")


def save_terminal_capture(transcript: Path) -> None:
    raw = transcript.read_text(encoding="utf-8").rstrip()
    lines = []
    for line in raw.splitlines():
        lines.extend(textwrap.wrap(line, width=94, replace_whitespace=False, drop_whitespace=False) or [""])
    text_font = font(23, mono=True)
    line_height = 34
    width = 1500
    height = max(650, 110 + line_height * len(lines))
    image = Image.new("RGB", (width, height), "#17191c")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((18, 18, width - 18, height - 18), radius=18, outline="#3c4147", width=3)
    draw.ellipse((42, 40, 62, 60), fill="#ff5f57")
    draw.ellipse((72, 40, 92, 60), fill="#febc2e")
    draw.ellipse((102, 40, 122, 60), fill="#28c840")
    y = 88
    for line in lines:
        color = "#e7e7e7"
        if line.startswith("TERMINAL"):
            color = "#78d398"
        elif line.startswith("Error") or "ERROR" in line:
            color = "#ff8a80"
        draw.text((45, y), line, font=text_font, fill=color)
        y += line_height
    image.save(FIGURES / f"{transcript.stem}.png")


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    rows = read_csv(RESULTS / "benchmark_summary.csv")
    save_overhead(rows)
    save_effectiveness(rows)
    save_outcomes(rows)
    save_architecture()
    for transcript in sorted((RESULTS / "transcripts").glob("*.txt")):
        save_terminal_capture(transcript)
    print(f"Figuras guardadas en {FIGURES}.")


if __name__ == "__main__":
    main()
