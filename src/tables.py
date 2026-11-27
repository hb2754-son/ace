"""헤더 클릭으로 오름차순/내림차순 정렬되고, 헤더와 값이 모두 가운데 정렬된 HTML 표."""
import html
import math

PALETTE = {
    "light": {"fg": "#1c2330", "bg": "#ffffff", "head": "#f0f2f6", "line": "#dfe3ea"},
    "dark": {"fg": "#e8ecf3", "bg": "#0e1117", "head": "#262c38", "line": "#2f3644"},
}


def sortable_table_html(df, columns, theme="light", sort_col=0, descending=True, height=520):
    """df: 원본 값 DataFrame. columns: [(df 컬럼명, 헤더 라벨, 서식 함수)].

    숫자 열은 값 자체로 정렬하고, 값이 없는(NaN) 칸은 항상 맨 아래로 보낸다.
    """
    c = PALETTE.get(theme, PALETTE["light"])
    head = "".join(
        f'<th data-i="{i}">{html.escape(label)}<span class="ar"></span></th>'
        for i, (_, label, _) in enumerate(columns)
    )
    body = []
    for row in df.to_dict("records"):
        cells = []
        for key, _, fmt in columns:
            v = row[key]
            missing = v is None or (isinstance(v, float) and math.isnan(v))
            text = "-" if missing else html.escape(fmt(v))
            sort_v = "" if missing else html.escape(str(v), quote=True)
            cells.append(f'<td data-v="{sort_v}">{text}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;font:14px "Malgun Gothic",sans-serif;color:{c['fg']};background:{c['bg']}}}
.w{{max-height:{height - 4}px;overflow:auto;border:1px solid {c['line']};border-radius:8px}}
table{{width:100%;border-collapse:collapse}}
th,td{{text-align:center;padding:7px 10px;border-bottom:1px solid {c['line']};white-space:nowrap}}
th{{position:sticky;top:0;background:{c['head']};cursor:pointer;user-select:none}}
th:hover{{filter:brightness(.95)}}
.ar{{display:inline-block;width:1em;color:#2563eb}}
</style></head><body><div class="w"><table id="t"><thead><tr>{head}</tr></thead>
<tbody>{"".join(body)}</tbody></table></div>
<script>
const t=document.getElementById('t'),tb=t.tBodies[0],ths=[...t.tHead.rows[0].cells];
let col={sort_col},desc={'true' if descending else 'false'};
function num(s){{return s===''?null:(isNaN(+s)?s:+s)}}
function sort(){{
  const rows=[...tb.rows];
  rows.sort((a,b)=>{{
    const x=num(a.cells[col].dataset.v),y=num(b.cells[col].dataset.v);
    if(x===null&&y===null)return 0; if(x===null)return 1; if(y===null)return -1;  // 빈 값은 항상 아래
    return (x<y?-1:x>y?1:0)*(desc?-1:1);
  }});
  rows.forEach(r=>tb.appendChild(r));
  ths.forEach((h,i)=>h.querySelector('.ar').textContent=i===col?(desc?'▼':'▲'):'');
}}
ths.forEach((h,i)=>h.onclick=()=>{{ if(col===i)desc=!desc; else{{col=i;desc=false;}} sort(); }});
sort();
</script></body></html>"""
