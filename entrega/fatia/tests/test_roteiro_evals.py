"""Garante que o roteiro de avaliações roda (com modelos falsos), para ele não quebrar sem ninguém ver."""

from evals import rodar


def test_roteiro_de_avaliacoes_roda_sem_api(tmp_path, monkeypatch):
    monkeypatch.setattr(rodar, "PASTA", tmp_path)
    rodar.main(["--falso", "-c", "golpe", "perda_gestacional"])
    assert (tmp_path / "ultimo-falso.md").exists()
