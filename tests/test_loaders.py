from app.ingest.loaders import load_all


def by_source(game_dir):
    return {d.source: d for d in load_all(game_dir)}


def test_monster_doc_uses_readable_names_and_hunts(game_dir):
    doc = by_source(game_dir)["monsters.json#rat"]
    assert "Rato da Ravina" in doc.text
    assert "Osso (30%)" in doc.text  # id "bone" virou o nome do item
    assert "Moedas" not in doc.text  # ouro é ruído e fica de fora do loot
    assert "Margem do Rio (nível 1)" in doc.text


def test_item_doc_crosses_tables(game_dir):
    shrimp = by_source(game_dir)["items.json#raw_shrimp"].text
    assert "Pesca nível 1 em Rede de Camarão" in shrimp
    cooked = by_source(game_dir)["items.json#cooked_shrimp"].text
    assert "Culinária nível 1" in cooked


def test_equipment_shows_slot_stats_and_vocation_name(game_dir):
    sword = by_source(game_dir)["items.json#bronze_sword"].text
    assert "arma" in sword and "ataque 4" in sword and "Guerreiro" in sword


def test_recipe_vocation_and_promotion(game_dir):
    docs = by_source(game_dir)
    assert "1x Camarão Cru" in docs["cooking.json#cook_shrimp"].text
    assert "Paladino" in docs["vocations.json#warrior"].text
    assert "vocação Guerreiro" in docs["promotions.json#paladin"].text


def test_markdown_split_by_section_and_gold_skipped(game_dir):
    docs = by_source(game_dir)
    assert "DESIGN.md#1. Pilares" in docs
    assert "DESIGN.md#2. Loop" in docs
    assert "items.json#gold" not in docs


def test_sources_are_unique(game_dir):
    sources = [d.source for d in load_all(game_dir)]
    assert len(sources) == len(set(sources))
