#!/usr/bin/env python3
"""Check EPUB structure and fidelity and all derived TTS text; never produces audio."""
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZIP_STORED, ZipFile
from posixpath import dirname, join, normpath

HERE = Path(__file__).resolve().parent
TR = HERE.parent
MD = TR / "metin" / "bolumler"
AUDIO = TR / "sesli_kitap" / "metinler"
EPUB = HERE / "pasifik_muhur.epub"
XHTML = "{http://www.w3.org/1999/xhtml}"

def prose(text):
    text = text.replace("🌑", "").replace("*", "")
    return " ".join(text.split())

def chapter_blocks(path):
    blocks = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if line == "---":
            blocks.append(("hr", ""))
        elif line.startswith("# "):
            blocks.append(("h1", prose(line[2:])))
        elif line.startswith("## "):
            blocks.append(("h2", prose(line[3:])))
        else:
            blocks.append(("p", prose(line)))
    return blocks

def verify():
    sources = sorted(MD.glob("[0-9][0-9]-*.md"))
    expected = list(range(1, 28))
    assert [int(p.name[:2]) for p in sources] == expected, "Chapter order or count"
    book_words = 0
    expected_tts = [f"bolum_{i:02d}.txt" for i in expected]
    assert sorted(p.name for p in AUDIO.glob("bolum_*.txt")) == expected_tts
    with ZipFile(EPUB) as z:
        assert z.testzip() is None, "Corrupt ZIP content"
        first = z.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == ZIP_STORED
        assert z.read("mimetype") == b"application/epub+zip"
        container = ET.fromstring(z.read("META-INF/container.xml"))
        opf_path = container.find(".//{*}rootfile").attrib["full-path"]
        opf = ET.fromstring(z.read(opf_path))
        manifest = {i.attrib["id"]: i.attrib for i in opf.findall(".//{*}manifest/{*}item")}
        resolve = lambda href: normpath(join(dirname(opf_path), href))
        for item in manifest.values():
            assert resolve(item["href"]) in z.namelist(), f"Missing: {item['href']}"
        spine = [manifest[i.attrib["idref"]]["href"] for i in opf.findall(".//{*}spine/{*}itemref")]
        expected_chapters = [f"bolum_{i:02d}.xhtml" for i in expected]
        assert [x for x in spine if re.fullmatch(r"bolum_\d+\.xhtml",x)] == expected_chapters
        assert len(spine) == 29 and "lisans.xhtml" in spine
        nav = next(x for x in manifest.values() if "nav" in x.get("properties","").split())
        links = [a.attrib["href"] for a in ET.fromstring(z.read(resolve(nav["href"]))).findall(".//"+XHTML+"a")]
        assert [x for x in links if re.fullmatch(r"bolum_\d+\.xhtml",x)] == expected_chapters
        for item in manifest.values():
            if item.get("media-type") in ("application/xhtml+xml","application/x-dtbncx+xml"):
                ET.fromstring(z.read(resolve(item["href"])))
        for num, source in zip(expected,sources):
            blocks = chapter_blocks(source)
            doc = ET.fromstring(z.read(resolve(f"bolum_{num:02d}.xhtml")))
            body = doc.find(XHTML+"body")
            actual = [(el.tag.split("}")[-1], prose("".join(el.itertext()))) for el in body]
            assert actual == blocks, f"EPUB differs from {source.name}"
            source_tts = [v for tag,v in blocks if tag=="p"]
            audio_tts = [prose(v) for v in (AUDIO/f"bolum_{num:02d}.txt").read_text(encoding="utf-8").splitlines() if v.strip()]
            assert audio_tts == source_tts, f"TTS differs from {source.name}"
            book_words += sum(len(v.split()) for v in source_tts)
    print(f"PASS: 27 ordered chapters, EPUB and TTS source parity; {book_words:,} prose tokens (whitespace).")
    print("PASS: ZIP CRC, uncompressed mimetype, OPF manifest/spine, navigation and XHTML parsing.")
    print("MP3 files were not generated or verified.")

if __name__ == "__main__":
    verify()
