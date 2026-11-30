"""Transformam os dados crus do jogo (JSON e Markdown) em Documents legíveis.

Por que não indexar o JSON cru? Porque o embedding entende linguagem natural muito melhor
que `{"hp": 30}`. Então cada registro vira uma ficha em português, e os ids internos
(ex.: "raw_shrimp") são trocados pelos nomes que o jogador vê ("Camarão Cru").

Também cruzamos tabelas: a ficha de um item diz quais monstros soltam e qual receita
produz, porque é isso que o jogador pergunta ("onde consigo X?").
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from app.ingest.documents import Document

GATHERING = {
    "mining.json": "Mineração",
    "fishing.json": "Pesca",
    "woodcutting.json": "Lenhador",
    "herbalism.json": "Herbalismo",
    "soulreaping.json": "Ceifa de Almas",
}
PRODUCTION = {
    "smithing.json": "Ferraria",
    "crafting.json": "Artesanato",
    "cooking.json": "Culinária",
    "alchemy.json": "Alquimia",
    "fletching.json": "Arqueria (flechas)",
    "jewelcrafting.json": "Joalheria",
    "runecraft.json": "Runas",
    "sigilism.json": "Sigilismo",
}
ITEM_FILES = ("items.json", "drop_sets.json", "boss_class_items.json")

SLOTS = {
    "weapon": "arma",
    "shield": "escudo",
    "helmet": "elmo",
    "armor": "armadura",
    "legs": "calças",
    "boots": "botas",
    "amulet": "amuleto",
    "ring": "anel",
    "cape": "capa",
}
STATS = {
    "attack": "ataque",
    "defense": "defesa",
    "hp": "vida",
    "mana": "mana",
    "speed": "velocidade",
    "crit": "crítico",
}


def _load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _pct(chance: float) -> str:
    return f"{chance * 100:.2f}".rstrip("0").rstrip(".") + "%"


class GameCatalog:
    """Carrega todas as tabelas e monta índices reversos (item → quem solta, quem produz)."""

    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.items: dict[str, dict] = {}
        for name in ITEM_FILES:
            for it in self.table(name):
                self.items.setdefault(it["id"], it)
        self.monsters = {m["id"]: m for m in self.table("monsters.json")}
        self.hunts = self.table("hunts.json")

        self.dropped_by: dict[str, list[tuple[str, float]]] = defaultdict(list)
        for m in self.monsters.values():
            for drop in m.get("loot", []):
                self.dropped_by[drop["item"]].append((m["name"], drop.get("chance", 1)))

        self.hunts_of_monster: dict[str, list[dict]] = defaultdict(list)
        for h in self.hunts:
            for mid in h.get("monsters", []):
                self.hunts_of_monster[mid].append(h)

        self.made_by: dict[str, list[str]] = defaultdict(list)
        self.gathered_at: dict[str, list[str]] = defaultdict(list)
        for fname, skill in PRODUCTION.items():
            for r in self.table(fname):
                self.made_by[r["output"]].append(f"{skill} nível {r['level']}")
        for fname, skill in GATHERING.items():
            for n in self.table(fname):
                self.gathered_at[n["item"]].append(f"{skill} nível {n['level']} em {n['name']}")

    def table(self, name: str) -> list[dict]:
        """Lê uma tabela do jogo; se o arquivo não existir, devolve lista vazia."""
        path = self.dir / name
        return _load(path) if path.exists() else []

    def name(self, item_id: str) -> str:
        return self.items.get(item_id, {}).get("name", item_id)

    def vocation_name(self, vocation_id: str) -> str:
        if not hasattr(self, "_vocations"):
            self._vocations = {v["id"]: v["name"] for v in self.table("vocations.json")}
        return self._vocations.get(vocation_id, vocation_id)

    def monster_name(self, monster_id: str) -> str:
        return self.monsters.get(monster_id, {}).get("name", monster_id)


# --- Um formatador por tipo de registro -------------------------------------------------


def item_doc(it: dict, cat: GameCatalog, file: str) -> Document:
    lines = [f"Item: {it['name']}."]
    if eq := it.get("equip"):
        slot = SLOTS.get(eq.get("slot", ""), eq.get("slot", "equipamento"))
        lines.append(f"Equipamento do tipo {slot}, nível mínimo {eq.get('level', 1)}.")
        if vocs := eq.get("vocations"):
            lines.append("Vocações: " + ", ".join(cat.vocation_name(v) for v in vocs) + ".")
        stats = [f"{STATS[k]} {v}" for k, v in eq.items() if k in STATS]
        if stats:
            lines.append("Atributos: " + ", ".join(stats) + ".")
    if "value" in it:
        # "moedas", não "de ouro": senão a palavra "ouro" aparece em quase toda ficha e
        # deixa de servir para achar o Minério de Ouro, o Veio de Ouro etc.
        lines.append(f"Vende por {it['value']} moedas.")
    if "tokenPrice" in it:
        lines.append(f"Custa {it['tokenPrice']} fichas de chefe.")
    if it.get("legendary"):
        lines.append("Item lendário.")
    if it.get("questItem"):
        lines.append("Item de missão.")
    if "boss" in it:
        lines.append(f"Cai do chefe {cat.monster_name(it['boss'])} ({_pct(it.get('chance', 0))}).")
    if made := cat.made_by.get(it["id"]):
        lines.append("Produzido com: " + "; ".join(made) + ".")
    if gathered := cat.gathered_at.get(it["id"]):
        lines.append("Coletado com: " + "; ".join(gathered) + ".")
    if drops := cat.dropped_by.get(it["id"]):
        best = sorted(drops, key=lambda d: -d[1])[:8]
        lines.append("Solto por: " + ", ".join(f"{n} ({_pct(c)})" for n, c in best) + ".")
    return Document(" ".join(lines), f"{file}#{it['id']}", it["name"], {"kind": "item"})


def _fmt_elements(value) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k} ({v})" for k, v in value.items())
    if isinstance(value, list):
        return ", ".join(map(str, value))
    return str(value)


def monster_doc(m: dict, cat: GameCatalog) -> Document:
    lines = [
        f"Monstro: {m['name']}. Vida {m['hp']}, ataque {m['attack']}, defesa {m['defense']},"
        f" XP {m['xp']}."
    ]
    if m.get("weak"):
        lines.append(f"Fraco contra: {_fmt_elements(m['weak'])}.")
    if m.get("resist"):
        lines.append(f"Resiste a: {_fmt_elements(m['resist'])}.")
    loot = [
        f"{cat.name(d['item'])} ({_pct(d.get('chance', 1))})"
        for d in m.get("loot", [])
        if d["item"] != "gold"
    ]
    if loot:
        lines.append("Loot: " + ", ".join(loot) + ".")
    if hunts := cat.hunts_of_monster.get(m["id"]):
        lines.append(
            "Aparece em: " + ", ".join(f"{h['name']} (nível {h['level']})" for h in hunts[:6]) + "."
        )
    return Document(" ".join(lines), f"monsters.json#{m['id']}", m["name"], {"kind": "monster"})


def hunt_doc(h: dict, cat: GameCatalog) -> Document:
    mons = ", ".join(cat.monster_name(m) for m in h.get("monsters", []))
    text = (
        f"Caçada: {h['name']}, na região {h['region']}. Nível recomendado {h['level']}."
        f" Monstros: {mons}."
    )
    if boss := h.get("boss"):
        text += f" Chefe: {cat.monster_name(boss)}."
    if key := h.get("key"):
        text += f" Exige a chave {cat.name(key)}."
    if quest := h.get("quest"):
        text += f" Ligada à missão {quest}."
    if focus := h.get("focus"):
        text += f" Foco: {focus}."
    return Document(text, f"hunts.json#{h['id']}", h["name"], {"kind": "hunt"})


def gathering_doc(n: dict, skill: str, file: str, cat: GameCatalog) -> Document:
    text = (
        f"Coleta ({skill}): {n['name']}, na região {n.get('region', '?')}. Nível {n['level']}"
        f" de {skill}. Produz {cat.name(n['item'])}. {n['xp']} XP a cada"
        f" {n['intervalMs'] / 1000:g}s."
    )
    return Document(text, f"{file}#{n['id']}", n["name"], {"kind": "gathering", "skill": skill})


def recipe_doc(r: dict, skill: str, file: str, cat: GameCatalog) -> Document:
    inputs = ", ".join(f"{q}x {cat.name(i)}" for i, q in r.get("inputs", {}).items())
    qty = r.get("outputQty", 1)
    text = (
        f"Receita ({skill}): {r['name']}. Exige nível {r['level']} de {skill}."
        f" Materiais: {inputs}. Resultado: {qty}x {cat.name(r['output'])}."
        f" {r['xp']} XP a cada {r['intervalMs'] / 1000:g}s."
    )
    if kills := r.get("kills"):
        text += f" Requer ter derrotado {kills['count']}x {cat.monster_name(kills['monster'])}."
    return Document(text, f"{file}#{r['id']}", r["name"], {"kind": "recipe", "skill": skill})


def vocation_doc(v: dict, promotions: dict[str, dict]) -> Document:
    base = v.get("base", {})
    promos = ", ".join(promotions[p]["name"] for p in v.get("promotions", []) if p in promotions)
    text = (
        f"Vocação: {v['name']}. Papel: {v['role']}. Mestre: {v['master']}."
        f" Atributos iniciais: vida {base.get('hp')}, mana {base.get('mana')},"
        f" ataque {base.get('attack')}, defesa {base.get('defense')}."
        f" Promoções: {promos}."
    )
    return Document(text, f"vocations.json#{v['id']}", v["name"], {"kind": "vocation"})


def promotion_doc(p: dict, vocations: dict[str, dict]) -> Document:
    voc = vocations.get(p["vocation"], {}).get("name", p["vocation"])
    text = f"Promoção: {p['name']} (vocação {voc}). Mestre: {p['master']}. {p['description']}"
    if p.get("tier"):
        text += f" Tier {p['tier']}."
    if p.get("requires"):
        text += f" Requer: {p['requires']}."
    return Document(text, f"promotions.json#{p['id']}", p["name"], {"kind": "promotion"})


def markdown_docs(path: Path) -> list[Document]:
    """Divide um Markdown por seções de nível 2 (##); a seção é a unidade de sentido."""
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^## ", text, flags=re.MULTILINE)
    docs = []
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        heading = heading.strip()
        body = body.strip().strip("-").strip()
        if body:
            docs.append(
                Document(f"{heading}\n{body}", f"{path.name}#{heading}", heading, {"kind": "doc"})
            )
    return docs


def load_all(data_dir: Path | str) -> list[Document]:
    """Ponto de entrada: todos os Documents da base de conhecimento."""
    data_dir = Path(data_dir)
    cat = GameCatalog(data_dir)
    docs: list[Document] = []

    for file in ITEM_FILES:
        docs += [item_doc(it, cat, file) for it in cat.table(file) if it["id"] != "gold"]
    docs += [monster_doc(m, cat) for m in cat.monsters.values()]
    docs += [hunt_doc(h, cat) for h in cat.hunts]
    for file, skill in GATHERING.items():
        docs += [gathering_doc(n, skill, file, cat) for n in cat.table(file)]
    for file, skill in PRODUCTION.items():
        docs += [recipe_doc(r, skill, file, cat) for r in cat.table(file)]

    vocations = {v["id"]: v for v in cat.table("vocations.json")}
    promotions = {p["id"]: p for p in cat.table("promotions.json")}
    docs += [vocation_doc(v, promotions) for v in vocations.values()]
    docs += [promotion_doc(p, vocations) for p in promotions.values()]

    for md in sorted(data_dir.glob("*.md")):
        docs += markdown_docs(md)

    # A fonte é a chave única (um item pode aparecer em mais de um arquivo).
    return list({d.source: d for d in docs}.values())
