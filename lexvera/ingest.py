from __future__ import annotations
import hashlib, json, re, urllib.request, time
from pathlib import Path
from html.parser import HTMLParser
from pypdf import PdfReader
from .db import connect,ROOT,RUNTIME,init

# Match section/rule headers only at the start of a line; never subclauses "(1)".
HEADER=re.compile(r"^\s*(?:\d{1,2}\s*\[\s*)?(?:Section|Rule)?\s*(\d{1,3}[A-Z]{0,2})\s*\.\s*([A-Z\[“][^\n]{1,400})$",re.I)
DASH=re.compile(r"[.—–]\s*[—–-]|\s+[—–-]\s+|[.—–]\s*(?=\(\d+\))")
CHAPTER=re.compile(r"^\s*(?:CHAPTER|PART)\s+[IVXLC\d]+\s*$",re.I)
SCHEDULE=re.compile(r"^\s*(?:THE\s+)?(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH)\s+SCHEDULE\b|^\s*(?:THE\s+)?SCHEDULE\s*\.?\s*$",re.I)

class HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]; self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","nav","footer","header"}: self.skip+=1
        elif not self.skip and tag in {"p","div","li","br","h1","h2","h3","h4","tr","section"}: self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in {"script","style","nav","footer","header"}: self.skip=max(0,self.skip-1)
        elif not self.skip and tag in {"p","div","li","h1","h2","h3","h4","section"}: self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip: self.parts.append(data)

def read_pages(path):
    if path.suffix.lower()==".pdf":
        reader=PdfReader(path)
        if reader.is_encrypted: raise ValueError("Encrypted PDFs are not supported.")
        if len(reader.pages)>500: raise ValueError("Maximum 500 PDF pages.")
        return [p.extract_text() or "" for p in reader.pages]
    if path.suffix.lower() in {".html",".htm"}:
        parser=HTMLText(); parser.feed(path.read_text(encoding="utf-8",errors="replace")); return ["".join(parser.parts)]
    raise ValueError("Upload a text-based PDF or HTML document.")

def parse_pages(pages,start_page=1):
    """Keep literal extracted body and page range, drop obvious navigation and TOC.
    For unusual layouts specify the first substantive page and inspect the preview.
    """
    sections=[]; current=None; seen=set(); started=False
    lines=[]
    for page,text in enumerate(pages,1):
        if page<start_page: continue
        for line in text.splitlines():
            s=line.strip()
            if not s or s.isdigit() or re.match(r"^\d*\s*(?:THE GAZETTE OF INDIA|IndiaCode\b)",s,re.I): continue
            lines.append((page,s))
    if not lines: raise ValueError("No selectable text found. OCR scanned files before uploading.")
    # For Acts, there may be a table of contents before the enacting clause.
    enact=[i for i,(_,line) in enumerate(lines) if re.search(r"BE it enacted by Parliament",line,re.I)]
    if enact: lines=lines[enact[-1]+1:]
    def finish():
        if current:
            current["body"]="\n".join(current.pop("_body")).strip()
            sections.append(current.copy())
    for page,line in lines:
        if CHAPTER.match(line): continue
        if started and SCHEDULE.match(line): break  # schedules kept in original, not silently treated as sections
        m=HEADER.match(line)
        if m:
            number,tail=m.group(1).upper(),m.group(2)
            sep=DASH.search(tail)
            # Section headers with no dash accepted when clearly formatted and not numbered footnotes.
            is_header=bool(sep or (len(tail)<=140 and (tail.endswith(".") or tail.endswith("]"))))
            # Ignore numbered footnotes and cross references.
            if re.match(r"(?:Ins\.|Subs\.|Omitted by|Vide|See |The words|The figures|Inserted by|Substituted by)",tail,re.I): is_header=False
            base=int(re.match(r"\d+",number).group())
            last=int(re.match(r"\d+",current["number"]).group()) if current else 0
            if is_header and number not in seen and (not started or last<=base<=last+12):
                if not started and base!=1: continue
                finish(); started=True; seen.add(number)
                heading=tail[:sep.start()].strip(" .—–") if sep else tail.rstrip(".")
                # Retain entire heading line verbatim as evidence, including clause text.
                current={"number":number,"heading":heading,"_body":[line],"page_start":page,"page_end":page}
                continue
        if current:
            current["_body"].append(line); current["page_end"]=page
    finish()
    if not sections: raise ValueError("No numbered provisions detected; check first page and source format.")
    return sections

def parse_profile(pages,profile):
    """Extract the original text between verified anchors for a known PDF edition."""
    lines=[(p,i,line.strip()) for p,text in enumerate(pages,1)
           for i,line in enumerate(text.splitlines())]
    positions={(p,i):j for j,(p,i,_) in enumerate(lines)}
    anchors=profile["anchors"]+[profile["end"]]
    boundaries=[]
    for a in anchors:
        j=positions.get((a["page"],a["line"]))
        if j is None or hashlib.sha256(" ".join(lines[j][2].split()).encode()).hexdigest()!=a["line_sha256"]:
            raise ValueError("PDF text layout differs from the verified profile; use pinned pypdf version.")
        boundaries.append(j)
    if any(b<=a for a,b in zip(boundaries,boundaries[1:])):
        raise ValueError("Invalid provision boundaries.")
    sections=[]
    for a,start,end in zip(anchors,boundaries,boundaries[1:]):
        body=[(p,line) for p,_,line in lines[start:end] if line and not line.isdigit()
              and not re.match(r"^\d*\s*(?:THE GAZETTE OF INDIA|IndiaCode\b)",line,re.I)]
        sections.append({"number":a["number"],"heading":a["heading"],
                         "body":"\n".join(line for _,line in body),
                         "page_start":body[0][0],"page_end":body[-1][0]})
    return sections

def ingest(path,meta,*,demo=False,reindex=False):
    path=Path(path)
    raw=path.read_bytes()
    if len(raw)>30*1024*1024: raise ValueError("Maximum file size is 30 MB.")
    checksum=hashlib.sha256(raw).hexdigest()
    profiles=json.loads((ROOT/"data/official_layouts.json").read_text())
    profile=profiles.get(meta["key"]) if not demo else None
    if profile:
        if profile["sha256"]!=checksum:
            raise ValueError("PDF checksum does not match the verified edition. Import a matching PDF or a separate version key.")
        sections=parse_profile(read_pages(path),profile)
    else:
        sections=parse_pages(read_pages(path),int(meta.get("start_page",1)))
    minimum=int(meta.get("min_sections",1))
    if len(sections)<minimum: raise ValueError(f"Parsed only {len(sections)} provisions; expected at least {minimum}. Review PDF layout.")
    originals=RUNTIME/"originals"; originals.mkdir(parents=True,exist_ok=True)
    dest=originals/(checksum+path.suffix.lower())
    dest.write_bytes(raw)
    with connect() as con:
        old=con.execute("SELECT id,sha256 FROM documents WHERE doc_key=?",(meta["key"],)).fetchone()
        if old:
            if old["sha256"]!=checksum:
                raise ValueError("That document key is already used by a different version. Use a new version key to preserve old research citations.")
            did=old["id"]
            if not reindex:
                count=con.execute("SELECT count(*) FROM sections WHERE document_id=?",(did,)).fetchone()[0]
                return {"key":meta["key"],"sections":count,"unchanged":True}
            existing={r[0] for r in con.execute("SELECT number FROM sections WHERE document_id=?",(did,))}
            extra=existing-{s["number"] for s in sections}
            if extra: raise ValueError("Unexpected legacy provision IDs: "+", ".join(sorted(extra))+". No records changed.")
            con.execute("UPDATE documents SET url=? WHERE id=?",(meta.get("url",""),did))
        else:
            did=con.execute("INSERT INTO documents(doc_key,title,kind,edition,url,original,sha256,demo) VALUES(?,?,?,?,?,?,?,?)",
                (meta["key"],meta["title"],meta["kind"],meta["edition"],meta.get("url",""),str(dest),checksum,int(demo))).lastrowid
        con.executemany("""INSERT INTO sections(document_id,number,heading,body,page_start,page_end) VALUES(?,?,?,?,?,?)
            ON CONFLICT(document_id,number) DO UPDATE SET heading=excluded.heading,body=excluded.body,
            page_start=excluded.page_start,page_end=excluded.page_end""",
            [(did,s["number"],s["heading"],s["body"],s["page_start"],s["page_end"]) for s in sections])
    return {"key":meta["key"],"sections":len(sections),"sha256":checksum}

def official(download=False,reindex=False):
    init(); results=[]
    for meta in json.loads((ROOT/"data/sources.json").read_text()):
        path=ROOT/"data/corpus"/meta["filename"]
        try:
            if not path.exists() and download:
                req=urllib.request.Request(meta["url"],headers={"User-Agent":"LEXVERA/0.1 research document fetch"})
                with urllib.request.urlopen(req,timeout=20) as response:
                    data=response.read(30*1024*1024+1)
                if not data.startswith(b"%PDF-") or len(data)>30*1024*1024: raise ValueError("Download was not a valid PDF.")
                path.write_bytes(data)
            if not path.exists(): raise FileNotFoundError(f"Missing {path.name}; download from {meta['url']}")
            results.append(ingest(path,meta,reindex=reindex))
        except Exception as e:
            results.append({"key":meta["key"],"error":str(e)})
    return results
