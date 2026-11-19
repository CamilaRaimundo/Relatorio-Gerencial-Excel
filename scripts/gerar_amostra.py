"""Gera a amostra pequena que vai para o git.

A base completa fica fora do versionamento: ela e grande e e reproduzivel por
semente, entao guardar o arquivo seria guardar o que o codigo ja sabe fazer.

A amostra e outra coisa. Ela existe para quem clona o repositorio conseguir
rodar o teste e abrir um arquivo no Excel sem gerar nada antes. Por isso ela
precisa ser pequena o bastante para o git e, ao mesmo tempo, conter todos os
tipos de defeito: uma amostra limpa nao provaria nada.

Rodar:  uv run python scripts/gerar_amostra.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from relatorio_gerencial.infrastructure.gerador import gerar_tudo  # noqa: E402
from shared.arquivos import tamanho_legivel  # noqa: E402
from shared.semente import Semente  # noqa: E402

# Tres meses escolhidos a dedo, nao os tres primeiros:
#   2025-01  formato padrao, ponto e virgula e data brasileira
#   2025-03  separador virgula, data ISO e coluna chamada "value"
#   2025-05  arquivo com BOM
# Juntos cobrem todos os tipos de defeito que a base inteira tem.
MESES_DA_AMOSTRA = ("2025-01", "2025-03", "2025-05")

LIMITE_EM_KB = 512


def main() -> int:
    destino = RAIZ / "data" / "sample"
    temporario = RAIZ / "data" / "_temp_amostra"

    if temporario.exists():
        shutil.rmtree(temporario)
    gerar_tudo(temporario, Semente())

    if destino.exists():
        shutil.rmtree(destino)
    (destino / "realizado").mkdir(parents=True)
    (destino / "orcamento").mkdir(parents=True)

    for competencia in MESES_DA_AMOSTRA:
        nome = f"lancamentos-{competencia}.csv"
        shutil.copy2(temporario / "realizado" / nome, destino / "realizado" / nome)

    # O orcamento inteiro e pequeno, entao vai completo: cortar ele faria a
    # DRE da amostra ficar sem comparacao em alguns meses.
    shutil.copy2(
        temporario / "orcamento" / "orcamento-2025.csv",
        destino / "orcamento" / "orcamento-2025.csv",
    )

    shutil.rmtree(temporario)

    total = sum(c.stat().st_size for c in destino.rglob("*") if c.is_file())
    print(f"amostra gravada em {destino}")
    for arquivo in sorted(destino.rglob("*.csv")):
        print(f"  {arquivo.relative_to(destino)}  {tamanho_legivel(arquivo)}")
    print(f"total: {total / 1024:.0f} KB")

    if total > LIMITE_EM_KB * 1024:
        print(f"ERRO: passou do limite de {LIMITE_EM_KB} KB para o git")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
