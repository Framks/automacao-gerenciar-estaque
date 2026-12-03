"""Relatórios do caixa para a conversa e para o admin: carrega o livro do período e monta texto, gráfico e planilha.

As contas são todas de app/domain/relatorios.py; aqui só se busca o livro e se escolhe o formato da resposta.
"""

import csv
import io
from collections.abc import Callable
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from app.conversa.modelos import Anexo, PedidoRelatorio, RespostaRelatorio
from app.domain import relatorios as rel
from app.domain.pagamento import NOME as NOME_PAGAMENTO
from app.domain.periodos import Periodo, resolver_periodo
from app.servicos.exportacao import seguro

MINIMO_DIAS_GRAFICO = 3


class Livro(Protocol):
    def carregar_livro(self, desde: datetime) -> tuple[list, list, list]: ...


def nome_arquivo(p: Periodo) -> str:
    if p.tipo == "mes":
        return f"caixa_{p.inicio:%Y-%m}.csv"
    if p.inicio == p.fim:
        return f"caixa_{p.inicio:%Y-%m-%d}.csv"
    return f"caixa_{p.inicio:%Y-%m-%d}_a_{p.fim:%Y-%m-%d}.csv"


def _num(valor) -> str:
    if valor is None:
        return ""
    texto = f"{Decimal(valor).normalize():f}"
    return texto.replace(".", ",")


def csv_ptbr(linhas: list[dict]) -> bytes:
    """CSV que o Excel em pt-BR abre certo: separador ";", vírgula decimal e BOM UTF-8."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(rel.COLUNAS_PLANILHA)
    for l in linhas:
        escritor.writerow([l["data"], l["hora"], seguro(l["tipo"]), seguro(l["produto_ou_descricao"]),
                           _num(l["quantidade"]), seguro(l["unidade"]), _num(l["valor"]),
                           NOME_PAGAMENTO.get(l["meio_pagamento"], l["meio_pagamento"]), seguro(l["cliente"])])
    return ("﻿" + saida.getvalue()).encode("utf-8")


class ServicoRelatorios:
    def __init__(self, livro: Livro, timezone: str = "America/Fortaleza",
                 grafico: Callable[[rel.RelatorioCaixa], bytes] | None = None):
        self._livro = livro
        self._tz = ZoneInfo(timezone)
        self._grafico = grafico

    def _carregar(self, p: Periodo):
        return self._livro.carregar_livro(datetime.combine(p.inicio, time.min, self._tz))

    def calcular(self, p: Periodo) -> rel.RelatorioCaixa:
        return rel.calcular(p, *self._carregar(p))

    def montar(self, pedido: PedidoRelatorio, hoje: date) -> RespostaRelatorio:
        formato = pedido.formato or "lista"
        periodo_falado = pedido.periodo or ("mes" if formato in ("grafico", "planilha", "por_dia") else None)
        p = resolver_periodo(periodo_falado, hoje)

        if formato == "planilha":
            linhas = rel.linhas_planilha(p, *self._carregar(p))
            if not linhas:
                texto = f"Não tem nada anotado {p.quando} para mandar na planilha."
                return RespostaRelatorio(texto, texto)
            nome = nome_arquivo(p)
            texto = (f"Mandei a planilha do caixa ({p.rotulo}), com {len(linhas)} linhas. "
                     "Ela abre no Excel e no Google Planilhas.")
            return RespostaRelatorio(texto, texto, [Anexo("document", csv_ptbr(linhas), "text/csv", nome)])

        r = self.calcular(p)
        if formato == "grafico":
            if self._grafico is None or len(r.dias_com_movimento) < MINIMO_DIAS_GRAFICO:
                texto = rel.texto_por_dia(r)
                if not r.vazio:
                    texto += "\nPoucos dias com movimento para um gráfico, então mandei a tabela."
                return RespostaRelatorio(texto, rel.fala(r))
            from app.servicos.graficos import legenda

            fala = rel.fala(r).replace(" Mandei a tabela por escrito.", " Mandei o gráfico.")
            return RespostaRelatorio(legenda(r), fala, [Anexo("image", self._grafico(r), "image/png",
                                                              f"{nome_arquivo(p)[:-4]}.png", legenda(r))])
        if formato == "pdf":
            if r.vazio:
                return RespostaRelatorio(rel.texto_lista(r), rel.fala(r))
            pdf_bytes = gerar_pdf_fechamento(rel.texto_lista(r))
            nome_pdf = f"{nome_arquivo(p)[:-4]}.pdf"
            return RespostaRelatorio(rel.texto_lista(r), rel.fala(r),
                                     [Anexo("document", pdf_bytes, "application/pdf", nome_pdf)])
        anexos = []
        if formato == "lista" and not r.vazio:
            pdf_bytes = gerar_pdf_fechamento(rel.texto_lista(r))
            anexos.append(Anexo("document", pdf_bytes, "application/pdf", f"{nome_arquivo(p)[:-4]}.pdf"))
        return RespostaRelatorio(rel.texto(r, formato), rel.fala(r), anexos)


def gerar_pdf_fechamento(texto: str) -> bytes:
    fontes = Path(__file__).parent / "fontes"
    fonte_titulo = ImageFont.truetype(str(fontes / "Lato-Bold.ttf"), 36)
    fonte_corpo = ImageFont.truetype(str(fontes / "Lato-Regular.ttf"), 24)
    fonte_negrito = ImageFont.truetype(str(fontes / "Lato-Bold.ttf"), 25)
    largura, altura, margem = 1240, 1754, 80
    paginas: list[Image.Image] = []

    def nova_pagina() -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
        img = Image.new("RGB", (largura, altura), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, largura, 130], fill="#0A2540")
        draw.text((margem, 44), "Meu Secretário - Fechamento do Caixa", fill="white", font=fonte_titulo)
        return img, draw, 170

    img, draw, y = nova_pagina()
    for linha in texto.splitlines():
        if y > altura - 100:
            paginas.append(img)
            img, draw, y = nova_pagina()
        destaque = linha.startswith(("Fechamento", "Vendido:", "Comprado:", "Total ", "Saldo do caixa"))
        draw.text((margem, y), linha, fill="#121212", font=fonte_negrito if destaque else fonte_corpo)
        y += 38 if linha.strip() else 20
    paginas.append(img)

    buf = io.BytesIO()
    paginas[0].save(buf, format="PDF", save_all=True, append_images=paginas[1:], resolution=150.0)
    return buf.getvalue()
