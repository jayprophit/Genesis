"""Index exact owner handoffs without assigning new programme requirement IDs.

Section references are source-local anchors, not permanent requirements.
The curated crosswalk is preliminary subject mapping, not implementation evidence.
"""
from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    ("master", "docs/historical/GENESIS_MASTER_HANDOFF_2026-12-25.txt",
     "a1ac243c60587d50099ec14b4b936e1f7f3bb397545f639bf36f31d1cbccc6e4",
     107480, 102, r"^## \*\*(\d+)\. (.*?)\*\*$"),
    ("low-bit", "docs/historical/GENESIS_LOW_BIT_VIRTUAL_CLOUD_HANDOFF_2026-12-25.txt",
     "b80c4d7baf688afd6c317ef2d194ea9ddb1976c3dea0fdcefb4d902f22497a3b",
     42964, 43, r"^# (\d+)\. (.+)$"),
)
INDEX = "docs/historical/HANDOFF_SECTION_INDEX.v1.json"
CROSSWALK = "50ca97b76dd8453fd33713017f6dbac2e4e60a832815174b7899e7c0247afda1"
PROJECTS = ("Aetherius_One", "Genesis", "Aetherius-OS", "Agent-Bridge", "MAT")
# Number = handoff section, following integers = existing INF topic candidates.
MASTER = """
1:23,176,177
2:23,24,26,47
3:3,4,177
4:172,328,332,616
5:323,328,332
6:180,208,230
7:199,204,209,214,578
8:180,120,121
9:186,187,193,199,531,538
10:202,231,232,239,240,590
11:191,541,542,543,579
12:2,200,206,539,588
13:286,288,420,421
14:22,39,294,300,309
15:69,70,85,88,100
16:14,15,104,105,537
17:51,52,58,65,537
18:58,209,214,577
19:401,405,152,153
20:27,60,182,123
21:401,404,405,406
22:404,405,179,190
23:275,401,411,426,441,442,443
24:182,405,407,614
25:180,101,118,28,173
26:153,154,155,156,164,165,166
27:61,130,154,164,165
28:26,179,183,263,341,385
29:131,132,133,152,160
30:161,162,159,297,558
31:131,140,142,149,169,357
32:25,137,138,139
33:169,330,311
34:3,81,82,83,615
35:69,101,120,357
36:170,24,329,333
37:27,83,266,267,269,615
38:89,91,92,93,95
39:152,153,292,300
40:153,556,615
41:107,110,129,276
42:52,65,70
43:9,11,68,559
44:44,206,278
45:15,47,68
46:206,224,552
47:20,21,107,113,124,276,280
48:15,606
49:15,35,271
50:15,35,104
51:15,55,105
52:199,271,606
53:199,606,607
54:267,592,593,594,595
55:197,210,561,595
56:34,62,266,268,598,599,601
57:11,12,27,216,553
58:6,9,10,13,115,263,470
59:18,341,374,391,392
60:197,309,561
61:47,239,309,568
62:39,197,294,309
63:47,309,336,567,568
64:39,134,336
65:197,561,592,595
66:303,307,308,309,335,336
67:197,210,561,569
68:187,532,562,570
69:319,565,566,567,569
70:47,336,566,567,568
71:210,269,561,562,563,564
72:197,582,563
73:592,593,595,601
74:34,50,65,270
75:301,309,561,565
76:207,316,569,574
77:22,47,309,323
78:311,316,402,475
79:51,58,300
80:169,311,330,397
81:22,176,177,178
82:47,176,178
83:23,24,176,329
84:22,176,178,317
85:23,46,329
86:23,277,591
87:24,169,170,329,393,600
88:24,47,170,176
89:1,174,175
90:131,132,140,160
91:22,176,177
92:24,47,170
93:288,329,420
94:24,329,410
95:172,328,616
96:25,339,409
97:3,405,615
98:72,73,81,83,615
99:28,185,208,328,612
100:66,282,283,284,285,289,603
101:5,6,7,8,13,404
102:22,24,47,176
"""
LOW_BIT = """
1:180,208,230
2:23,66,282
3:275,286,420,421
4:286,420,421,479
5:286,422,473,479
6:182,286,403,404,421,473,479
7:182,404,405
8:404,405,407
9:5,7,145,447
10:4,172,328
11:3,81,82,83
12:83,160,615
13:7,13,145,192,200
14:182,404,405,614
15:200,202,231,239,539
16:22,39,294,309
17:161,558,591
18:23,32,46,329
19:191,204,579
20:191,192,579,589
21:274,426,428,446,479
22:464,475
23:273,452,475
24:484,487,509
25:402,475,479
26:580,587
27:192,540
28:7,13,145,447
29:8,167,173
30:26,179,183,341
31:32,33,99,299
32:169,289,329,330,473,479
33:15,104,537
34:198,207,569
35:47,566,567,479
36:47,309,567,568
37:22,176,328
38:23,176,178
39:172,328,616
40:22,176,329
41:208,405,578
42:23,24,47
43:23,176,329
"""

def pairs(text):
    return {int(a): [f"INF-{int(n):03}" for n in b.split(",")]
            for a,b in (line.split(":") for line in text.strip().splitlines())}

def owner(source, n):
    if source == "master":
        if n <= 5 or 29 <= n <= 33 or 75 <= n <= 92 or n in (95, 96, 97, 102):
            return "Aetherius_One"
        if 6 <= n <= 18 or n in (93, 94):
            return "Genesis"
        if 34 <= n <= 37 or n in (56, 98):
            return "Agent-Bridge"
        if 60 <= n <= 73 or n == 55:
            return "MAT"
        return "Aetherius-OS"
    if n in (6,7,8,9,14,21,28,29,30):
        return "Aetherius-OS"
    if n in (11,13,31):
        return "Agent-Bridge"
    if n in (10,17,18,32,38,39,40,42,43):
        return "Aetherius_One"
    return "Genesis"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def build(root=ROOT):
    sources = []
    for sid,path,want,size,count,pattern in SOURCES:
        raw = (root / path).read_bytes()
        if len(raw) != size or digest(raw) != want:
            raise ValueError(f"Original source integrity failure: {sid}")
        lines = raw.splitlines(keepends=True)
        headings = []
        for i,line in enumerate(lines):
            m = re.fullmatch(pattern, line.decode("utf-8").rstrip("\r\n"))
            if m:
                headings.append((i,int(m[1]),m[2]))
        if [x[1] for x in headings] != list(range(1,count+1)):
            raise ValueError(f"Unexpected section sequence: {sid}")
        mapping = pairs(MASTER if sid == "master" else LOW_BIT)
        if set(mapping) != set(range(1,count+1)):
            raise ValueError("Missing or extra section mapping")
        sections = []
        for j,(start,num,title) in enumerate(headings):
            end = headings[j+1][0] if j+1 < len(headings) else len(lines)
            candidates = mapping[num]
            if len(set(candidates)) != len(candidates) or any(
                    not re.fullmatch(r"INF-\d{3}", rid) or
                    not 1 <= int(rid[4:]) <= 620 for rid in candidates):
                raise ValueError("Invalid candidate ID list")
            sections.append({"section":num,"title":title,
                             "start_line":start+1,"end_line":end,
                             "sha256":digest(b"".join(lines[start:end])),
                             "proposed_owner":owner(sid,num),
                             "candidate_requirement_ids":candidates,
                             "mapping_status":"candidate_subject_mapping_pending_atomic_review",
                             "implementation_status":"not_assessed",
                             "independent_verified":False})
        sources.append({"source_id":sid,"path":path,"sha256":want,"bytes":size,
                        "preamble_end_line":headings[0][0],
                        "preamble_sha256":digest(b"".join(lines[:headings[0][0]])),
                        "sections":sections})
    return {"schema":"genesis.historical-handoff-section-index/v1",
            "source_count":2,"section_count":145,
            "requirement_baseline":{"repository":"jayprophit/Aetherius_One",
                                    "commit":"cf36d180814776a8e8d6d803b844c43f6711afa4c37c019f285657fa49665c58",
                                    "path":"registry/REQUIREMENT_CROSSWALK.json","sha256":CROSSWALK},
            "coverage":"Original two handoff files only; not exhaustive Genesis chat-project coverage",
            "mapping_limit":"Proposed ownership and subject candidates are not atomically mapped requirements, feature parity, implementation or acceptance.",
            "sources":sources}

def verify_crosswalk(index, p):
    raw=Path(p).read_bytes()
    if digest(raw) != CROSSWALK:
        raise ValueError("Crosswalk baseline digest mismatch")
    ids={r["requirement_id"] for r in json.loads(raw)["requirements"]}
    if ids != {f"INF-{n:03}" for n in range(1,621)}:
        raise ValueError("Unexpected requirement baseline IDs")
    for source in index["sources"]:
        for section in source["sections"]:
            if not set(section["candidate_requirement_ids"]) <= ids:
                raise ValueError("Unknown candidate requirement ID")
    return len(ids)

def main():
    index=build()
    expected=json.dumps(index,indent=2,ensure_ascii=False)+"\n"
    if "--write" in sys.argv:
        (ROOT/INDEX).write_text(expected,encoding="utf-8")
    elif (ROOT/INDEX).read_text(encoding="utf-8") != expected:
        raise SystemExit("Section index is stale")
    if "--crosswalk" in sys.argv:
        verify_crosswalk(index,sys.argv[sys.argv.index("--crosswalk")+1])
    print("Verified exact source bytes and 145 numbered section locators")

if __name__=="__main__":
    main()
