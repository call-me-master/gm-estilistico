"""Gera icone.ico (executável) e icone.png a partir do sprite do Mestre. Uso: python gerar_icone.py"""
from PIL import Image, ImageDraw

from pixelart import celulas_do_icone

N = 32  # o ícone é desenhado numa grade de 32 x 32 células


def desenhar(tamanho: int) -> Image.Image:
    grade = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    for x, y, cor in celulas_do_icone():
        grade.putpixel((x, y), tuple(int(cor[i:i + 2], 16) for i in (1, 3, 5)) + (255,))
    img = grade.resize((tamanho, tamanho), Image.NEAREST)
    # cantos arredondados
    mascara = Image.new("L", (tamanho, tamanho), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, tamanho - 1, tamanho - 1), radius=tamanho // 6, fill=255)
    img.putalpha(mascara)
    return img


if __name__ == "__main__":
    base = desenhar(256)
    base.save("icone.png")
    base.save("icone.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icone.ico e icone.png gerados")
