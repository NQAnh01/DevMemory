const el = s => document.querySelector(s)
const kinds = {flow:ui.flowSingle,bug:ui.bugSingle,architecture:ui.architecture,rule:ui.ruleSingle}
const states = {open:ui.open,fixed:ui.fixed,draft:ui.draft,verified:ui.verified}
const statuses = JSON.parse(el("#kind")?.dataset.statuses || "{}")
const engine = {missing:ui.missing,sleeping:ui.sleeping,active:ui.running,error:ui.modelError}
function node(tag,text) {
  const n=document.createElement(tag)
  n.textContent=text
  return n
}
async function request(path, options) {
  const r=await fetch(path,options).catch(()=>{throw new Error(ui.network)})
  if (r.status===401) { location.replace("/login"); throw new Error(ui.expiredSession) }
  if (r.status===409) throw new Error(ui.conflict)
  if (r.status===422) throw new Error(ui.invalidNote)
  if (r.status===403) throw new Error(ui.denied)
  if (!r.ok) throw new Error(path==="/export" ? ui.exportError : ui.loadError)
  return r
}
async function fetchData(path, options) {
  return (await request(path,options)).json()
}
function pagination(data) {
  for (const pager of document.querySelectorAll(".pager")) {
    pager.hidden=data.pages<=1
    pager.querySelector("span").textContent=ui.page+" "+data.page+" / "+data.pages
    for (const [selector,delta] of [[".prev",-1],[".next",1]]) {
      const button=pager.querySelector(selector)
      const page=data.page+delta
      button.disabled=page<1 || page>data.pages
      button.onclick=()=>search(page)
    }
  }
}
function showDetail(info,canWrite,manage) {
  el("#detail-title").textContent=info.title
  const meta=el("#detail-features")
  const badges=node("div","")
  featureNav.chips(badges,info.feature_codes||[],true)
  meta.replaceChildren(node("strong",ui.features),badges,node("small",info.module+" · "+info.key+" · "+states[info.status]))
  el("#note-body").textContent=info.body
  for (const [key,value] of [["proof",info.evidence],["files",info.files.join("\n")],["revision",info.revision]]) {
    const field=el("#note-"+key)
    field.textContent=value||""
    field.parentElement.hidden=!value
  }
  el("#edit").hidden=!canWrite||(!manage&&info.status==="verified")
  el("#edit").onclick=()=>openEditor(info)
  el("#detail").showModal()
  el("#detail .modal-body").scrollTop=0
}
function fold(text) {
  return text.toLowerCase().normalize("NFD").replace(/\p{M}/gu,"").replaceAll("đ","d")
}
function marked(tag,value,words) {
  const out=node(tag,"")
  if (!words.length) {
    out.textContent=value
    return out
  }
  // Build text nodes only. Titles and excerpts can contain literal markup.
  for (const part of value.split(/([\p{L}\p{N}\p{M}]+)/u)) {
    const term=fold(part)
    const last=words.at(-1)
    const hit=words.includes(term) || (/^\p{L}{3,}$/u.test(last) && term.startsWith(last))
    out.append(hit ? node("mark",part) : part)
  }
  return out
}
let seq=0, timer, currentPage=1
let exportFilters=null, exporting=false
function updateExport(filters,total=0) {
  exportFilters=total ? {filters,total} : null
  renderExport()
}
function renderExport() {
  const button=el("#export-md")
  button.disabled=exporting || !exportFilters
  button.setAttribute("aria-busy",String(exporting))
  const count=exportFilters ? " ("+exportFilters.total+")" : ""
  button.querySelector("span").textContent=exporting ? ui.exporting : ui.exportMd+count
}
async function exportMarkdown() {
  if (!exportFilters || exporting) return
  const snapshot=exportFilters
  exporting=true
  renderExport()
  try {
    const response=await request("/export",{
      method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify(snapshot.filters)
    })
    if(response.status===204) {
      if(snapshot===exportFilters) await search()
      return
    }
    const filename=response.headers.get("content-disposition")?.match(/filename="([a-z0-9_-]+\.md)"/i)?.[1]
    if(!filename || !response.headers.get("content-type")?.startsWith("text/markdown")) throw Error(ui.exportError)
    const link=document.createElement("a")
    link.href=URL.createObjectURL(await response.blob())
    link.download=filename
    document.body.append(link)
    link.click()
    link.remove()
    setTimeout(()=>URL.revokeObjectURL(link.href),30000)
  }catch(e){
    if(snapshot===exportFilters) el("#info").textContent=e.message || ui.exportError
  }finally{
    exporting=false
    renderExport()
  }
}
async function search(page=1) {
  clearTimeout(timer)
  featureNav.sync()
  const query=el("#q").value.trim()
  const words=fold(query).match(/[\p{L}\p{N}]+/gu)||[]
  const top=el("#toolbar").getBoundingClientRect().top
  if (top<=1) el("#results-start").scrollIntoView({block:"start"})

  const id=++seq, project=el("#project").value, notes=el("#notes")
  updateExport(null)
  const filters={
    project,query,kind:el("#kind").value||null,
    feature:el("#feature-filter").value||null,module:el("#module-filter").value||null,
    status:el("#status-filter").value||null,semantic:el("#semantic").checked
  }
  const manage=el("#project").selectedOptions[0].dataset.manage==="1"
  const canWrite=el("#project").selectedOptions[0].dataset.write==="1"
  el("#new").hidden=el("#edit").hidden=!canWrite
  for (const button of document.querySelectorAll(".pager button")) button.disabled=true
  notes.setAttribute("aria-busy","true")
  el("#info").textContent=ui.loading
  try {
    const data=await fetchData("/search",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...filters,page})})
    if (seq!==id) return
    notes.replaceChildren()
    currentPage=data.page
    updateExport(filters,data.total)
    pagination(data)
    el("#engine").textContent=engine[data.encoder]
    for (const [field,title] of Object.entries(kinds)){
      const card=el("#stat-"+field)
      card.querySelector("b").textContent=data.counts[field]||0
      const breakdown=Object.entries(data.by_status[field]).map(([key,n])=>n+" "+states[key]).join(" · ")
      card.querySelector("small").textContent=breakdown
      card.title=breakdown
      card.setAttribute("aria-pressed",el("#kind").value===field)
    }
    const status={recent:ui.recent,hybrid:ui.hybrid,keyword:ui.keyword}
    const start=(data.page-1)*data.page_size
    const range=data.pages>1 ? (start+1)+"–"+(start+data.items.length)+" / " : ""
    el("#info").textContent=status[data.mode]+" · "+range+data.total+" "+(data.total===1?ui.oneNote:ui.manyNotes)+
      (data.pending?" · "+ui.pending+" · "+data.pending:"")+
      (data.issues.length? " · "+ui.review+" · "+data.issues.join(", "):"")
    if (!data.items.length) {
      const empty=filters.feature && !query && !filters.kind && !filters.module
      notes.append(node("p",empty?(filters.feature==="unclassified"?ui.emptyUnclassified:ui.emptyFeature):ui.noNotes))
    }
    for(const n of data.items){
      const row=node("button","")
      const glyph=el("#stat-"+n.kind+" .tile").cloneNode(true)
      const main=node("span",""), state=node("span",states[n.status])
      main.className="note-content"
      state.className="tag "+({open:"bug",fixed:"good",verified:"good",draft:"rule"}[n.status])
      const meta=node("span","")
      meta.className="note-meta"
      meta.append(state,node("small",displayDate(n.updated)))
      glyph.title=kinds[n.kind]
      const title=marked("strong",n.title,words)
      const preview=marked("span",n.excerpt,words)
      title.title=n.title
      const badges=node("span","")
      featureNav.chips(badges,n.feature_codes||[])
      if(filters.feature==="unclassified")badges.append(node("small",n.key))
      main.append(title,preview,badges)
      row.append(glyph,main,node("small",n.module||"shared"),meta)
      row.setAttribute("aria-label",[kinds[n.kind],n.title,n.module,states[n.status]].join(" · "))
      row.onclick=async()=>{
        try{
          const info=await fetchData("/notes/"+project+"/"+n.kind+"/"+n.key)
          if(seq!==id)return
          showDetail(info,canWrite,manage)
        }catch(e){el("#info").textContent=e.message}
      }
      notes.append(row)
    }
  }catch(e){
    if(seq===id){
      notes.replaceChildren()
      pagination({page:1,pages:1})
      el("#info").textContent=e.message
    }
  }finally{
    if(seq===id) notes.removeAttribute("aria-busy")
  }
}
function changeKind(kind,status=null,page=1) {
  el("#kind").value = kind
  const filter = el("#status-filter")
  const choices = statuses[kind] || []
  filter.replaceChildren(filter.options[0], ...choices.map(v=>new Option(states[v],v)))
  filter.value = choices.includes(status)?status:""
  filter.hidden = filter.disabled = !choices.length
  return search(page)
}

if(el("#search")){
const projectParam=new URLSearchParams(location.search).get("project")
if([...el("#project").options].some(o=>o.value===projectParam)) el("#project").value=projectParam
for (const card of document.querySelectorAll("#stats button")) {
  card.onclick=()=>changeKind(el("#kind").value===card.dataset.kind?"":card.dataset.kind)
}
el("#close").onclick=()=>el("#detail").close()
el("#new").onclick=()=>openEditor()
el("#dismiss-editor").onclick=el("#cancel").onclick=()=>el("#editor").close()
el("#export-md").onclick=exportMarkdown
el("#q").oninput=()=>{
  updateExport(null)
  ++seq
  clearTimeout(timer)
  for(const pager of document.querySelectorAll(".pager")) pager.hidden=true
  timer=setTimeout(()=>search(),el("#q").value ? 350 : 0)
}
el("#search").onsubmit=e=>{e.preventDefault();search()}
el("#kind").onchange=()=>changeKind(el("#kind").value)
el("#status-filter").onchange=()=>search()
el("#semantic").onchange=()=>search()
featureNav.init()
}
window.addEventListener("pageshow",e=>{ if(e.persisted)location.reload() })

function openEditor(note={},menu=false) {
  const project = el("#project").value
  const form = el("#write"), fields = form.elements, error = el("#save-error")
  el("#detail").close()
  el("#editor-title").textContent = (note.hash ? ui.edit : ui.newNote) + " · " + project
  error.hidden=true
  featureNav.edit(note.feature_codes)
  featureNav.setupMenu(menu)
  fields.module.value=note.module||el("#module-filter").value||"shared"
  fields.kind.value=note.kind || el("#kind").value || "flow"
  fields.kind.disabled=fields.key.disabled=Boolean(note.hash)||menu
  fields.module.disabled=menu
  for (const k of ["key","title","body","evidence","revision"]) fields[k].value=note[k]||""
  fields.files.value=(note.files||[]).join("\n")
  fields.status.onchange=()=>{
    fields.evidence.required=["verified","fixed"].includes(fields.status.value)
  }
  fields.kind.onchange=()=>{
    const canVerify=el("#project").selectedOptions[0].dataset.manage==="1"
    const options=statuses[fields.kind.value].filter(v=>v!=="verified" || canVerify)
    fields.status.replaceChildren(...options.map(v=>new Option(states[v],v)))
    if(note.status) fields.status.value=note.status
    fields.status.onchange()
  }
  fields.kind.onchange()
  form.onsubmit=async event=>{
    event.preventDefault()
    if(!el("#menu-entry").hidden)return
    const body={feature_codes:featureNav.labels(),files:fields.files.value.split("\n").map(f=>f.trim()).filter(Boolean)}
    for (const k of ["module","kind","key","title","body","status","evidence","revision"]) body[k]=fields[k].value
    const submit=form.querySelector("button[type=submit]")
    submit.disabled=true
    try {
      await fetchData("/notes",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({project,note:body,expected_hash:note.hash||""})})
      el("#editor").close()
      if(!note.hash) el("#q").value=""
      await featureNav.refresh(note.hash?currentPage:1)
    } catch(e) {
      error.textContent=e.message
      error.hidden=false
    } finally {submit.disabled=false}
  }
  el("#editor").showModal()
  el("#editor .modal-body").scrollTop=0
  if(menu)el("#menu-name").focus()
}

document.getElementById("workflow-link")?.addEventListener("click", function () {
  this.href = "/workflows?" + new URLSearchParams({project: document.getElementById("project").value});
});
