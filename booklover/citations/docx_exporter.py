"""Direct Word (.docx) Exporter for Naskium with Live Footnotes (Phase 3).
Generates valid OpenXML DOCX files containing research articles and syntheses,
with live, clickable standard footnotes for citations and quotes.
Pure Python, zero external dependencies.
"""
import os
import pathlib
import xml.sax.saxutils
import zipfile
from typing import List


def export_synthesis_to_docx(title: str, text: str, footnotes: List[str], output_path: str) -> bool:
    """Generate a clean Word .docx document with a title, body paragraphs, and real footnotes."""
    try:
        content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/>
</Types>"""

        rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

        doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>
</Relationships>"""

        fn_body = []
        for i, fn in enumerate(footnotes, start=1):
            clean_fn = xml.sax.saxutils.escape(str(fn))
            fn_body.append(f"""  <w:footnote w:id="{i}">
    <w:p>
      <w:pPr><w:pStyle w:val="FootnoteText"/><w:bidi/></w:pPr>
      <w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteRef/></w:r>
      <w:r><w:t xml:space="preserve"> {clean_fn}</w:t></w:r>
    </w:p>
  </w:footnote>""")

        footnotes_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>
  <w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>
{''.join(fn_body)}
</w:footnotes>"""

        doc_paras = []
        clean_title = xml.sax.saxutils.escape(title.strip() or "Untitled Research Synthesis")
        doc_paras.append(
            f"""<w:p><w:pPr><w:jc w:val="center"/><w:bidi/></w:pPr>"""
            f"""<w:r><w:rPr><w:b/><w:sz w:val="36"/></w:rPr><w:t>{clean_title}</w:t></w:r></w:p>"""
        )

        paras = text.split("\n\n")
        fn_idx = 1
        for p in paras:
            p_clean = xml.sax.saxutils.escape(p.strip())
            if not p_clean:
                continue
            fn_ref = ""
            if fn_idx <= len(footnotes):
                fn_ref = f"""<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteReference w:id="{fn_idx}"/></w:r>"""
                fn_idx += 1
            doc_paras.append(
                f"""<w:p><w:pPr><w:spacing w:line="360" w:lineRule="auto"/><w:bidi/></w:pPr>"""
                f"""<w:r><w:rPr><w:sz w:val="26"/></w:rPr><w:t>{p_clean}</w:t></w:r>{fn_ref}</w:p>"""
            )

        doc_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    {''.join(doc_paras)}
  </w:body>
</w:document>"""

        dest = pathlib.Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", content_types)
            z.writestr("_rels/.rels", rels)
            z.writestr("word/_rels/document.xml.rels", doc_rels)
            z.writestr("word/document.xml", doc_xml)
            z.writestr("word/footnotes.xml", footnotes_xml)
        return True
    except Exception:
        return False
