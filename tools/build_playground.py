#!/usr/bin/env python3
"""构建零后端、零外链的离线合同审查互动工作台（docs/index.html），供 GitHub Pages 发布。"""

from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from crc import __version__, list_contracts, load_benchmarks, load_laws  # noqa: E402


def build() -> pathlib.Path:
    contracts = {d["type"]: d for d in list_contracts()}
    laws = load_laws()
    benchmarks = load_benchmarks()
    sample = (ROOT / "examples" / "contract_sample.md").read_text(encoding="utf-8")

    payload = {
        "version": __version__,
        "contracts": contracts,
        "laws": laws,
        "benchmarks": benchmarks,
        "sample": sample,
    }
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>contract-review-checklist v{__version__} · 中文合同三观四步离线速检台</title>
<style>
:root {{
  --bg:#f8fafc; --surface:#ffffff; --ink:#0f172a; --muted:#475569; --line:#e2e8f0;
  --brand:#1e3a5f; --danger:#b91c1c; --danger-bg:#fee2e2; --warn:#b45309; --warn-bg:#fef3c7;
  --ok:#15803d; --ok-bg:#dcfce7;
}}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; line-height:1.6; }}
header {{ background:var(--brand); color:#fff; padding:28px 20px; }}
.wrap {{ max-width:1100px; margin:0 auto; padding:0 16px; }}
h1 {{ margin:4px 0 8px; font-size:26px; }}
.lead {{ margin:0; opacity:.9; font-size:14px; max-width:780px; }}
.tabs {{ display:flex; gap:8px; margin:20px 0 16px; flex-wrap:wrap; }}
.tab {{ border:1px solid var(--line); background:#fff; padding:8px 16px; border-radius:8px; cursor:pointer; font-weight:600; font-size:14px; color:var(--muted); }}
.tab.active {{ background:var(--brand); color:#fff; border-color:var(--brand); }}
.panel {{ display:none; }}
.panel.active {{ display:block; }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; align-items:start; }}
.card {{ background:var(--surface); border:1px solid var(--line); border-radius:12px; padding:18px; margin-bottom:14px; }}
label {{ display:block; font-size:13px; font-weight:600; color:var(--muted); margin:8px 0 4px; }}
select, input, textarea {{ width:100%; padding:9px 10px; border:1px solid #cbd5e1; border-radius:8px; font-size:14px; font-family:inherit; }}
textarea {{ min-height:260px; resize:vertical; }}
.btn {{ border:1px solid var(--line); background:#fff; padding:8px 14px; border-radius:8px; cursor:pointer; font-size:13px; font-weight:600; }}
.btn.primary {{ background:var(--brand); color:#fff; border-color:var(--brand); }}
.kpis {{ display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin-bottom:14px; }}
.kpi {{ background:#f8fafc; border:1px solid var(--line); border-radius:8px; padding:12px; text-align:center; }}
.kpi .v {{ font-size:22px; font-weight:700; }}
.kpi .k {{ font-size:12px; color:var(--muted); }}
.tag {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:12px; font-weight:600; }}
.t-fatal, .t-danger {{ background:var(--danger-bg); color:var(--danger); }}
.t-major, .t-caution {{ background:var(--warn-bg); color:var(--warn); }}
.t-minor, .t-note, .t-standard {{ background:var(--ok-bg); color:var(--ok); }}
.item {{ border-bottom:1px solid var(--line); padding:10px 0; font-size:14px; }}
.item:last-child {{ border-bottom:none; }}
.muted {{ color:var(--muted); font-size:13px; }}
footer {{ text-align:center; color:var(--muted); font-size:12px; padding:24px 16px; }}
@media (max-width:780px) {{ .grid {{ grid-template-columns:1fr; }} }}
main, .grid > *, .card, .panel, .wrap {{ min-width:0; }}
.card {{ overflow-wrap:anywhere; }}
button:focus-visible,a:focus-visible {{ outline:3px solid #b88630; outline-offset:3px; }}
.btn:disabled {{ opacity:.55; cursor:not-allowed; }}
.actions {{ display:flex; flex-wrap:wrap; gap:8px; margin:12px 0; align-items:center; }}
.review-note {{ background:#f4f6f3; border-left:3px solid var(--brand); padding:12px 14px; margin:12px 0; line-height:1.7; font-size:14px; }}
.review-note p {{ margin:4px 0; }}
.review-note button, .jump {{ font:inherit; color:var(--brand); border:0; background:none; cursor:pointer; text-decoration:underline; text-underline-offset:3px; padding:4px; }}
details > summary {{ cursor:pointer; color:var(--brand); font-weight:600; }}
.card mark {{ background:#ffe7a3; color:#302317; }}
.grid select, .grid input {{ max-width:100%; }}
@media(max-width:600px) {{
  .grid {{ display:block; }}
  .card {{ padding:14px; }}
  h1 {{ font-size:23px; }}
  .tabs {{ gap:5px; }}
  .tab {{ padding:9px; font-size:13px; }}
  .wrap {{ padding-inline:12px; }}
  .card pre {{ white-space:pre-wrap; overflow-wrap:anywhere; }}
  .card textarea {{ font-size:16px; }}
}}
</style>
</head>
<body>
<header>
  <div class="wrap">
    <div style="font-size:12px;opacity:.85;font-weight:700;">contract-review-checklist v{__version__} · 100% 浏览器本地离线运行</div>
    <h1>中文合同「三观四步」在线速检与清单工作台</h1>
    <p class="lead">从风险提示跳回原句，核对修改建议，再把待确认的问题带去谈判。关键词只能提示检查位置，不能证明条款有效或无风险。</p>
  </div>
</header>

<main class="wrap">
  <div style="font:14px/1.65 sans-serif;color:var(--muted)">本页在浏览器内处理，刷新后清空。请只使用虚构或脱敏内容。 <a style="color:var(--brand)" href="https://github.com/liujunchao-nju/contract-review-checklist">源码与使用说明</a></div>
  <div class="tabs">
    <button class="tab active" onclick="switchTab('audit', this)">合同速检与自动识别</button>
    <button class="tab" onclick="switchTab('checklist', this)">三观四步可勾选清单</button>
    <button class="tab" onclick="switchTab('laws', this)">63 条法条白名单与市场基准</button>
  </div>

  <section id="tab-audit" class="panel active">
    <div class="grid">
      <div class="card">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
          <div>
            <label for="auditType">合同类型</label>
            <select id="auditType" onchange="runAudit()"></select>
          </div>
          <div>
            <label for="auditParty">审查立场</label>
            <select id="auditParty" onchange="runAudit()">
              <option value="">中立口径</option>
              <option value="甲方">甲方</option>
              <option value="乙方" selected>乙方</option>
            </select>
          </div>
        </div>
        <label for="contractText">合同正文（已预置示例合同）</label>
        <textarea id="contractText" oninput="runAudit()"></textarea>
        <div style="margin-top:10px;display:flex;gap:8px;">
          <button class="btn primary" onclick="runAudit()">重新速检</button>
          <button class="btn" onclick="resetSample()">恢复示例合同</button>
        </div>
      </div>
      <div class="card">
        <div id="auditSummary"></div>
        <div id="evidence" class="review-note"></div>
        <div class="actions">
          <button class="btn" id="saveReview">导出复核清单</button>
          <button class="btn" id="freeze">以此版为基线</button>
        </div>
        <div id="changes" role="status"></div>
        <div id="auditDetails"></div>
      </div>
    </div>
  </section>

  <section id="tab-checklist" class="panel">
    <div class="card">
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:end;margin-bottom:14px;">
        <div style="min-width:220px;"><label>合同类型</label><select id="clType" onchange="renderChecklist()"></select></div>
        <div style="min-width:160px;"><label>立场视角</label>
          <select id="clParty" onchange="renderChecklist()">
            <option value="">中立口径</option><option value="甲方">甲方</option><option value="乙方">乙方</option>
          </select>
        </div>
        <div id="clProgress" style="font-weight:700;color:var(--brand);padding-bottom:8px;"></div>
      </div>
      <div id="clBody"></div>
    </div>
  </section>

  <section id="tab-laws" class="panel">
    <div class="card">
      <label for="lawSearch">检索经核验现行法条（63 条）</label>
      <input id="lawSearch" placeholder="输入关键词或条号，如：违约金、格式条款、585、竞业限制..." oninput="renderLaws()">
      <div id="lawBody" style="margin-top:12px;"></div>
    </div>
  </section>
</main>

<footer>contract-review-checklist · 开源仓库 github.com/liujunchao-nju/contract-review-checklist · 仅供初审提醒，不构成法律意见。</footer>

<script>
const DATA = {data_json};
const byId = id => document.getElementById(id);
function make(tag, text, parent, cls = "") {{
  const el = document.createElement(tag);
  el.className = cls;
  el.textContent = text;
  parent.append(el);
  return el;
}}
function downloadText(name, content) {{
  const url = URL.createObjectURL(new Blob([content], {{type:"text/plain;charset=utf-8"}}));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}}
const RISK_LABELS = {{ fatal: "致命", major: "重要", minor: "一般", note: "提示" }};
const DIM_LABELS = {{ macro: "一、宏观审查（交易结构）", meso: "二、中观审查（合同形式）", micro: "三、微观审查（条款文本）" }};

function switchTab(id, btn) {{
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById("tab-" + id).classList.add("active");
}}

function norm(s) {{ return (s || "").replace(/\\s+/g, ""); }}

function detectType(text) {{
  const head = norm(text.split(/\\r?\\n/).slice(0, 5).join(" "));
  const body = norm(text);
  let best = {{ type: "common", score: 0 }};
  Object.values(DATA.contracts).forEach(doc => {{
    if (doc.type === "common") return;
    let sc = 0;
    const lbl = norm(doc.label);
    if (lbl && head.includes(lbl)) sc += 12;
    else if (lbl && body.includes(lbl)) sc += 4;
    (doc.clauses || []).forEach(cl => {{
      if ((cl.keywords || []).some(k => k.length >= 2 && body.includes(norm(k)))) sc += 1;
    }});
    if (sc > best.score) best = {{ type: doc.type, score: sc }};
  }});
  return best.score >= 3 ? best.type : "common";
}}

function compose(type) {{
  const common = DATA.contracts.common;
  const spec = type === "common" ? null : DATA.contracts[type];
  const docs = spec ? [common, spec] : [common];
  const clauses = [], red_flags = [], checks = {{ macro: [], meso: [], micro: [] }};
  docs.forEach(d => {{
    clauses.push(...(d.clauses || []));
    red_flags.push(...(d.red_flags || []));
    ["macro", "meso", "micro"].forEach(k => checks[k].push(...((d.checks || {{}})[k] || [])));
  }});
  return {{ type, label: (spec || common).label, clauses, red_flags, checks }};
}}

// Work with UTF-16 offsets because setSelectionRange uses them too.
function indexText(text) {{
  let compact = "", line = 1;
  const offsets = [], lines = [];
  for (let i=0; i<text.length; i++) {{
    if (text[i] === "\\n") line++;
    if (/\\s/.test(text[i])) continue;
    compact += text[i];
    offsets.push(i);
    lines.push(line);
  }}
  return terms => {{
    const matches = [];
    for (const term of new Set(terms)) {{
      const key = norm(term);
      if (!key) continue;
      let at = compact.indexOf(key);
      while (at >= 0) {{
        matches.push({{matched:term, start:offsets[at], end:offsets[at+key.length-1]+1, line:lines[at]}});
        at = compact.indexOf(key, at+key.length);
      }}
    }}
    matches.sort((a,b)=>a.start-b.start || b.end-a.end);
    const hits=[];
    for(const item of matches){{
      if(hits.length && item.start < hits[hits.length-1].end) continue;
      let left=item.start, right=item.end;
      while(left>0 && !/[。；！？;\\n]/.test(text[left-1])) left--;
      while(right<text.length && !/[。；！？;\\n]/.test(text[right])) right++;
      item.sentence=text.slice(left,right).trim();
      const nearby=norm(text.slice(Math.max(left,item.start-24),Math.min(right,item.end+12)));
      item.caution=/(?:不享有|不拥有|不具有|不得|禁止|无权|不保留|并非|不适用|不再|没有|不承担|不应|否认)/.test(nearby);
      hits.push(item);
    }}
    return hits;
  }};
}}

function unmatched(first, second) {{
  const remaining = new Map();
  const key = f=>JSON.stringify([f.name, norm(f.sentence)]);
  for(const f of second) remaining.set(key(f), (remaining.get(key(f))||0)+1);
  return first.filter(f=>{{
    const n=remaining.get(key(f))||0;
    if(!n) return true;
    remaining.set(key(f),n-1);
    return false;
  }});
}}
let baseline = null;
const decisions = new Map();
byId("contractText").addEventListener("input",()=>decisions.clear(),true);
function showEvidence(text, flags, covered, missing, comp, party) {{
  const area = byId("evidence");
  area.replaceChildren();
  const context = comp.type + "|" + party;
  const list = [...new Set(flags.map(f => f.name))];
  const snapshot = {{context, flags:list, occurrences:flags, gaps:missing.map(c => c.name)}};
  const diff = byId("changes");
  diff.replaceChildren();
  if (baseline) {{
    diff.className = "review-note";
    if (baseline.context !== context) {{
      diff.textContent = "合同类型或立场发生变化。请切回原设置，或重新固定基线。";
    }} else {{
      for (const [label, a, b] of [["新增信号",list,baseline.flags],["不再命中",baseline.flags,list],
        ["新增缺口",snapshot.gaps,baseline.gaps],["补回条款",baseline.gaps,snapshot.gaps]]) {{
        make("p",label+"　"+(a.filter(x=>!b.includes(x)).join("、") || "无"),diff);
      }}
      const removed = unmatched(baseline.occurrences, flags);
      const added = unmatched(flags, baseline.occurrences);
      make("strong","命中原句 · 减少 "+removed.length+" 处，增加 "+added.length+" 处",diff);
      for(const [label,group] of [["原稿",removed],["现稿",added]]) {{
        for(const f of group) make("p",label+"第 "+f.line+" 行 · "+f.name+" · "+f.sentence,diff);
      }}
      make("small","按规则和原句比较，忽略空白和行号。改写记为一减一增，仍需核对上下文。",diff);
    }}
    make("button","取消基线",diff).onclick=()=>{{baseline=null; diff.className="";runAudit();}};
  }}
  byId("freeze").onclick=()=>{{baseline=snapshot;runAudit();}};
  make("strong","风险词复核 · "+list.length+" 条规则，共 "+flags.length+" 处",area);
  make("p","逐处判断主体、例外与否定表述。关键词和附列依据仅供回查。",area);
  const items = [];
  function addRow(f, parent, risk) {{
    const box = make("div","",parent);
    box.style.marginBlock="12px";
    const jump = make("button","第 "+f.line+" 行 · "+f.name,box);
    jump.onclick=()=>{{
      const input=byId("contractText");
      input.focus(); input.setSelectionRange(f.start,f.end);
      input.scrollTop=Math.max(0,(f.line-3)*(parseFloat(getComputedStyle(input).lineHeight)||22));
    }};
    const excerpt=make("div","",box);
    excerpt.append(text.slice(Math.max(0,f.start-25),f.start));
    make("mark",text.slice(f.start,f.end),excerpt);
    excerpt.append(text.slice(f.end,f.end+32));
    if (!risk) return;
    if(f.caution) make("strong","附近含否定或限制词，请核对适用对象和范围。",box);
    const key=JSON.stringify([context, f.id, f.start, f.end]);
    const choice=make("select","",box);
    choice.setAttribute("aria-label",f.name+"的处理方式");
    for(const value of ["待复核","拟修改","保留并说明","非本条风险"]) make("option",value,choice);
    choice.value=decisions.get(key)||"待复核";
    choice.onchange=()=>decisions.set(key,choice.value);
    for(const k of f.basis||[]) {{
      const law=DATA.laws[k];
      if(!law) continue;
      const more=make("details","",box);
      make("summary",k+" · "+law.title,more);
      make("p",law.text,more);
    }}
    items.push({{f,choice}});
  }}
  if (!flags.length) make("p","未命中预设信号，仍需核对条款内容。",area);
  for (const f of flags) addRow(f,area,true);
  const more=make("details","",area);
  make("summary","查看清单要素首处命中 · "+covered.length+" 项",more);
  for (const cl of covered) addRow(cl,more,false);
  byId("saveReview").onclick=()=>{{
    const lines=[comp.label+" · "+(party||"中立")+" · 人工复核清单","仅列规则、行号和处置，不含合同正文。",""];
    for(const {{f,choice}} of items) lines.push("第 "+f.line+" 行  "+f.name+(f.caution?"（核对否定或限制）":"")+"  "+choice.value+"  "+(f.basis||[]).join("、"));
    for(const cl of missing) lines.push("待确认是否缺少  "+cl.name);
    downloadText("合同复核清单.txt",lines.join("\\n"));
  }};
}}

function runAudit() {{
  const rawType = document.getElementById("auditType").value;
  const party = document.getElementById("auditParty").value;
  const text = document.getElementById("contractText").value;
  const actualType = rawType === "auto" ? detectType(text) : rawType;
  const comp = compose(actualType);
  const body = norm(text);
  const missing = [], covered = [], flags = [];
  const locate = indexText(text);
  comp.clauses.forEach(cl => {{
    const kws = [cl.name, ...(cl.keywords || []), ...(cl.aliases || [])];
    const hit = kws.find(k => k && body.includes(norm(k)));
    if (hit) covered.push({{ ...cl, ...locate(kws)[0] }});
    else if (cl.required) missing.push(cl);
  }});
  comp.red_flags.forEach(fl => {{
    const kws = [fl.name, ...(fl.patterns || [])];
    const hit = kws.find(k => k && body.includes(norm(k)));
    if (hit) for(const match of locate(kws)) flags.push({{ ...fl, ...match }});
  }});
  flags.sort((a,b) => a.start - b.start);
  showEvidence(text, flags, covered, missing, comp, party);
  const cov = comp.clauses.length ? Math.round(covered.length / comp.clauses.length * 100) : 0;
  document.getElementById("auditSummary").innerHTML = `
    <div style="margin-bottom:10px;font-weight:700;">识别类型：${{comp.label}} (<code>${{actualType}}</code>) · 立场：${{party || "中立"}}</div>
    <div class="kpis">
      <div class="kpi"><div class="v">${{cov}}%</div><div class="k">条款覆盖率</div></div>
      <div class="kpi"><div class="v" style="color:var(--danger)">${{missing.length}}</div><div class="k">必备条款缺失</div></div>
      <div class="kpi"><div class="v" style="color:var(--warn)">${{flags.length}}</div><div class="k">风险词出现次数</div></div>
    </div>`;
  let html = "<h3>必备条款未见</h3>";
  html += missing.length ? missing.map(c => `<div class="item"><strong>${{c.name}}</strong>${{c.redline ? `<div class="muted">建议增补：${{c.redline}}</div>` : ""}}</div>`).join("") : '<p class="muted">必备条款已全部检出。</p>';
  html += "<h3>风险信号预警</h3>";
  html += flags.length ? [...new Map(flags.map(f=>[f.name,f])).values()].map(f => {{
    const rem = f.remediation && party && f.remediation[party] ? `<div style="color:var(--brand);font-size:13px;margin-top:4px;">建议改法（${{party}}）：${{f.remediation[party]}}</div>` : "";
    return `<div class="item"><span class="tag t-${{f.risk || 'note'}}">${{RISK_LABELS[f.risk] || f.risk}}</span> <strong>${{f.name}}</strong>（命中：<code>${{f.matched}}</code>）<div class="muted">${{f.message || ""}}</div>${{rem}}</div>`;
  }}).join("") : '<p class="muted">未命中预置风险信号词。</p>';
  document.getElementById("auditDetails").innerHTML = html;
}}

function renderChecklist() {{
  const t = document.getElementById("clType").value;
  const party = document.getElementById("clParty").value;
  const comp = compose(t);
  let html = "";
  ["macro", "meso", "micro"].forEach(dim => {{
    html += `<h3>${{DIM_LABELS[dim]}}</h3>`;
    comp.checks[dim].forEach(it => {{
      const risk = (party && it.risk_by_party && it.risk_by_party[party]) ? it.risk_by_party[party] : it.risk;
      const pnote = (party && it.party_notes && it.party_notes[party]) ? `<div style="color:var(--brand);font-size:13px;">${{party}}提示：${{it.party_notes[party]}}</div>` : "";
      html += `<div class="item"><label style="display:flex;gap:8px;align-items:flex-start;margin:0;color:var(--ink);font-weight:500;">
        <input type="checkbox" class="cl-box" onchange="updateProgress()" style="width:auto;margin-top:4px;">
        <span><span class="tag t-${{risk}}">${{RISK_LABELS[risk] || risk}}</span> ${{it.question}}${{pnote}}<div class="muted">依据：${{(it.basis || []).join("；") || "-"}}</div></span>
      </label></div>`;
    }});
  }});
  document.getElementById("clBody").innerHTML = html;
  updateProgress();
}}

function updateProgress() {{
  const all = document.querySelectorAll(".cl-box").length;
  const done = document.querySelectorAll(".cl-box:checked").length;
  document.getElementById("clProgress").textContent = `已核对 ${{done}} / ${{all}} 项`;
}}

function renderLaws() {{
  const q = (document.getElementById("lawSearch").value || "").trim().toLowerCase();
  const rows = Object.values(DATA.laws).filter(r => !q || JSON.stringify(r).toLowerCase().includes(q));
  document.getElementById("lawBody").innerHTML = rows.slice(0, 65).map(r =>
    `<div class="item"><strong>${{r.law}}第${{r.article}}条</strong>（${{r.title}}）<div class="muted">${{r.text}}</div></div>`
  ).join("");
}}

function resetSample() {{ decisions.clear(); document.getElementById("contractText").value = DATA.sample; runAudit(); }}

const typeList = Object.values(DATA.contracts).sort((a, b) => (a.type === "common" ? -1 : a.label.localeCompare(b.label)));
document.getElementById("auditType").innerHTML = `<option value="auto">自动识别（auto）</option>` + typeList.map(d => `<option value="${{d.type}}">${{d.label}} (${{d.type}})</option>`).join("");
document.getElementById("clType").innerHTML = typeList.map(d => `<option value="${{d.type}}">${{d.label}} (${{d.type}})</option>`).join("");
document.getElementById("clType").value = "sales";
resetSample();
renderChecklist();
renderLaws();
</script>
</body>
</html>
"""
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


if __name__ == "__main__":
    p = build()
    print(f"已生成 {p} ({p.stat().st_size / 1024:.1f} KB)")
