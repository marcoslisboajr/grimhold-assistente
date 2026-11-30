"""Dados mínimos do jogo, inventados para os testes (não dependem de data/raw)."""

import json

import pytest


@pytest.fixture
def game_dir(tmp_path):
    tables = {
        "items.json": [
            {"id": "gold", "name": "Moedas de Ouro"},
            {"id": "bone", "name": "Osso", "value": 1},
            {"id": "raw_shrimp", "name": "Camarão Cru", "value": 2},
            {"id": "cooked_shrimp", "name": "Camarão Frito", "value": 5},
            {
                "id": "bronze_sword",
                "name": "Espada de Bronze",
                "equip": {"slot": "weapon", "level": 1, "attack": 4, "vocations": ["warrior"]},
            },
        ],
        "monsters.json": [
            {
                "id": "rat",
                "name": "Rato da Ravina",
                "hp": 30,
                "attack": 6,
                "defense": 2,
                "xp": 1,
                "loot": [{"item": "gold", "chance": 1}, {"item": "bone", "chance": 0.3}],
            }
        ],
        "hunts.json": [
            {
                "id": "river_bank",
                "name": "Margem do Rio",
                "region": "Ravina Selvagem",
                "level": 1,
                "monsters": ["rat"],
            }
        ],
        "fishing.json": [
            {
                "id": "shrimp_spot",
                "name": "Rede de Camarão",
                "region": "Ravina Selvagem",
                "level": 1,
                "intervalMs": 3000,
                "xp": 314,
                "item": "raw_shrimp",
            }
        ],
        "cooking.json": [
            {
                "id": "cook_shrimp",
                "name": "Camarão Frito",
                "level": 1,
                "intervalMs": 2000,
                "xp": 136,
                "inputs": {"raw_shrimp": 1},
                "output": "cooked_shrimp",
            }
        ],
        "vocations.json": [
            {
                "id": "warrior",
                "name": "Guerreiro",
                "role": "Corpo a corpo",
                "master": "Hellel",
                "promotions": ["paladin"],
                "base": {"hp": 150, "mana": 30, "attack": 17, "defense": 10},
            }
        ],
        "promotions.json": [
            {
                "id": "paladin",
                "vocation": "warrior",
                "name": "Paladino",
                "master": "Hellel",
                "description": "Passiva: +15% vida.",
            }
        ],
    }
    for name, rows in tables.items():
        (tmp_path / name).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "DESIGN.md").write_text(
        "# Título\n\n## 1. Pilares\nUma atividade por vez.\n\n## 2. Loop\nEscolher e rodar.\n",
        encoding="utf-8",
    )
    return tmp_path
