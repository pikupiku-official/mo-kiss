"""Build the game font from the unmodified inputs listed in fonts/README.md."""
from pathlib import Path
from shutil import copyfile
import sys

from fontTools import subset
from fontTools.ttLib import TTCollection, TTFont, newTable
from fontTools.ttLib.tables.E_B_D_T_ import ebdt_bitmap_format_7
from fontTools.ttLib.tables.E_B_L_C_ import eblc_index_sub_table_1


def add_strike(font, source):
    strike = source["EBLC"].strikes[0]
    data = source["EBDT"].strikeData[0]
    cmap = font.getBestCmap()
    glyphs = {name: cmap[cp] for cp, name in source.getBestCmap().items() if cp in cmap}
    result = {}
    for table in strike.indexSubTables:
        assert table.imageFormat in (5, 7)
        for name in table.names:
            if name not in glyphs:
                continue
            original = data[name]
            glyph = ebdt_bitmap_format_7(None, font)
            glyph.imageData = original.imageData
            glyph.metrics = table.metrics if table.imageFormat == 5 else original.metrics
            result[glyphs[name]] = glyph

    # Sparse glyph IDs fall through to the original outline at this ppem.
    index = eblc_index_sub_table_1(None, font)
    index.indexFormat, index.imageFormat = 1, 7
    index.names = sorted(result, key=font.getGlyphID)
    strike.indexSubTables = [index]
    font["EBLC"].strikes.append(strike)
    font["EBDT"].strikeData.append(result)


def prepare_face(font, family):
    postscript = family.replace(" ", "") + "-Regular"
    names = {1: family, 3: postscript + "-1.0", 4: family,
             5: "Version 1.00", 6: postscript, 16: family}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID].encode(record.getEncoding())
    for tag in ("EBLC", "EBDT"):
        font[tag] = newTable(tag)
        font[tag].version = 2.0
    font["EBLC"].strikes = []
    font["EBDT"].strikeData = []


def date_face(folder):
    path = folder / "KH-Dot-Hibiya-32.ttf"
    font = TTFont(path, recalcTimestamp=False)
    for tag in ("EBLC", "EBDT", "FFTM"):
        del font[tag]
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    small = subset.Subsetter(options=options)
    small.populate(text="0123456789/")
    small.subset(font)
    prepare_face(font, "Mokiss Date")
    add_strike(font, TTFont(path))
    return font


def build_face(folder, family, strikes):
    font = TTFont(folder / "BIZUDGothic-Regular.ttf", recalcTimestamp=False)
    del font["DSIG"]
    prepare_face(font, family)
    for face in strikes:
        add_strike(font, TTFont(folder / f"JF-Dot-{face}.ttf"))
    return font


def export_web_font(root):
    web = root / "tools/dev/ks-editor"
    fonts = root / "fonts"
    font = TTFont(fonts / "MokissGothic.ttc", fontNumber=0, recalcTimestamp=False)
    font.flavor = "woff"
    font.save(web / "MokissGothic.woff")
    copyfile(fonts / "MokissGothic-OFL.txt", web / "MokissGothic-OFL.txt")


def build(folder):
    collection = TTCollection()
    collection.fonts = [
        build_face(folder, "Mokiss Gothic",
                   ("Shinonome12", "Shinonome14", "Shinonome16", "Ayu18", "Ayu20")),
        build_face(folder, "Mokiss Kappa", ("Kappa20",)),
    ]
    root = Path(__file__).resolve().parents[1]
    date_face(folder).save(root / "fonts/MokissDate.ttf")
    collection.save(root / "fonts/MokissGothic.ttc")
    export_web_font(root)


if __name__ == "__main__":
    build(Path(sys.argv[1]))

