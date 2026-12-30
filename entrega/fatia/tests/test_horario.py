from datetime import datetime

import pytest

from girassol.config import FUSO
from girassol.horario import proximo_expediente, quando_a_equipe_responde


@pytest.mark.parametrize(
    "quando,esperado",
    [
        (datetime(2026, 11, 19, 14, 0), "em instantes"),             # quinta à tarde
        (datetime(2026, 11, 19, 22, 47), "amanhã a partir das 9h"),  # quinta à noite
        (datetime(2026, 11, 20, 7, 30), "hoje a partir das 9h"),     # sexta de madrugada
        (datetime(2026, 11, 20, 18, 0), "segunda a partir das 9h"),  # sexta 18h em ponto (conversa 2)
        (datetime(2026, 11, 22, 3, 0), "amanhã a partir das 9h"),    # domingo de madrugada
    ],
)
def test_quando_a_equipe_responde(quando, esperado):
    assert quando_a_equipe_responde(quando.replace(tzinfo=FUSO)) == esperado


def test_proximo_expediente_de_sexta_a_noite_e_segunda():
    assert proximo_expediente(datetime(2026, 11, 20, 22, 0, tzinfo=FUSO)) == datetime(2026, 11, 23, 9, 0, tzinfo=FUSO)
