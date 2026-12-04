"""Answer segmentation shared by local tests and the Snowflake UDF."""

import re

def split_answer(answer):
    blocks = re.findall(r"```[\s\S]*?(?:```|$)|(?:(?!```)[\s\S])+", answer or "")
    pieces = []
    for block in blocks:
        units = [block] if block.startswith("```") else re.split(r"\n\s*\n", block)
        for unit in units:
            unit = unit.strip()
            while len(unit) > 1200:
                cut = unit.rfind("\n", 0, 1201)
                if cut < 600:
                    cut = unit.rfind(" ", 0, 1201)
                if cut <= 0:
                    cut = 1200
                pieces.append(unit[:cut])
                unit = unit[cut:].strip()
            if unit:
                pieces.append(unit)
    chunks = []
    for piece in pieces:
        if chunks and len(chunks[-1]) + 2 + len(piece) <= 1200:
            chunks[-1] += "\n\n" + piece
        else:
            chunks.append(piece)
    return chunks
