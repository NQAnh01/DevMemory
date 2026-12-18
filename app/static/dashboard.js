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
async function fetchData(path, options) {
  const r=await fetch(path,options).catch(()=>{throw new Error(ui.network)})
  if (r.status===401) { location.replace("/login"); throw new Error(ui.expiredSession) }
  if (r.status===409) throw new Error(ui.conflict)
  if (r.status===422) throw new Error(ui.invalidNote)
  if (r.status===403) throw new Error(ui.denied)
  if (!r.ok) throw new Error(ui.loadError)
  return r.json()
}
let seq=0
async function search() {
  const id=++seq, project=el("#project").value, notes=el("#notes")
  const manage=el("#project").selectedOptions[0].dataset.manage==="1"
  const canWrite=el("#project").selectedOptions[0].dataset.write==="1"
  el("#new").hidden=el("#edit").hidden=!canWrite
  notes.replaceChildren()

  el("#info").textContent=ui.loading
  try {
    const data=await fetchData("/search",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({
        project,query:el("#q").value,kind:el("#kind").value||null,
        status:el("#status-filter").value||null,semantic:el("#semantic").checked
      })})
    if (seq!==id) return
    el("#engine").textContent=engine[data.encoder]
    for (const [field,title] of Object.entries(kinds)){
      const card=el("#stat-"+field)
      card.querySelector("b").textContent=data.counts[field]||0
      if(field==="bug") card.querySelector("small").textContent=data.open+" "+ui.openCount
      card.setAttribute("aria-pressed",el("#kind").value===field)
    }
    const status={recent:ui.recent,hybrid:ui.hybrid,keyword:ui.keyword}
    el("#info").textContent=status[data.mode]+" · "+data.items.length+" "+(data.items.length===1?ui.oneNote:ui.manyNotes)+" ("+ui.limit+")"+
      (data.pending?" · "+ui.pending+" · "+data.pending:"")+
      (data.issues.length? " · "+ui.review+" · "+data.issues.join(", "):"")
    if (!data.items.length) notes.append(node("p",ui.noNotes))
    for(const n of data.items){
      const row=node("button","")
      const glyph=el("#stat-"+n.kind+" .tile").cloneNode(true)
      const main=node("span",""), state=node("span",states[n.status])
      main.className="note-content"
      state.className="tag "+({open:"bug",fixed:"good",verified:"good",draft:"rule"}[n.status])
      main.append(node("small",kinds[n.kind]+" · "+(n.module||"shared")+" · "+displayDate(n.updated)),node("strong",n.title),node("span",n.excerpt))
      row.append(glyph,main,state)
      row.onclick=async()=>{
        try{
          const info=await fetchData("/notes/"+project+"/"+n.kind+"/"+n.key)
          if(seq!==id)return
          el("#detail h2").textContent=info.title
          el("#detail pre").textContent=[info.body,info.evidence&&ui.proof+"\n"+info.evidence,...info.files,info.revision].filter(Boolean).join("\n\n")
          el("#edit").hidden=!canWrite||(!manage&&info.status==="verified")
          el("#edit").onclick=()=>openEditor(info)
          el("#detail").showModal()
        }catch(e){el("#info").textContent=e.message}
      }
      notes.append(row)
    }
  }catch(e){if(seq===id)el("#info").textContent=e.message}
}
function changeKind(kind) {
  el("#kind").value = kind
  const filter = el("#status-filter")
  const choices = statuses[kind] || []
  filter.replaceChildren(filter.options[0], ...choices.map(v=>new Option(states[v],v)))
  filter.value = ""
  filter.hidden = filter.disabled = !choices.length
  return search()
}

if(el("#search")){
const projectParam=new URLSearchParams(location.search).get("project")
if([...el("#project").options].some(o=>o.value===projectParam)) el("#project").value=projectParam
for (const card of document.querySelectorAll("#stats button")) {
  card.onclick=()=>changeKind(el("#kind").value===card.dataset.kind?"":card.dataset.kind)
}
el("#close").onclick=()=>el("#detail").close()
el("#new").onclick=()=>openEditor()
el("#cancel").onclick=()=>el("#editor").close()
el("#search").onsubmit=e=>{e.preventDefault();search()}
el("#project").onchange=()=>{history.replaceState(null,"","/?project="+el("#project").value);el("#q").value=""; search()}
el("#kind").onchange=()=>changeKind(el("#kind").value)
el("#status-filter").onchange=search
el("#semantic").onchange=search
changeKind(el("#kind").value)
}
window.addEventListener("pageshow",e=>{ if(e.persisted)location.reload() })

function openEditor(note={}) {
  const project = el("#project").value
  const form = el("#write"), fields = form.elements, error = el("#save-error")
  el("#detail").close()
  el("#editor-title").textContent = (note.hash ? ui.edit : ui.newNote) + " · " + project
  error.hidden=true
  fields.module.value=note.module||"shared"
  fields.kind.value=note.kind || el("#kind").value || "flow"
  fields.kind.disabled=fields.key.disabled=Boolean(note.hash)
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
    const body={files:fields.files.value.split("\n").map(f=>f.trim()).filter(Boolean)}
    for (const k of ["module","kind","key","title","body","status","evidence","revision"]) body[k]=fields[k].value
    const submit=form.querySelector("button[type=submit]")
    submit.disabled=true
    try {
      await fetchData("/notes",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({project,note:body,expected_hash:note.hash||""})})
      el("#editor").close()
      el("#q").value=""
      await changeKind("")
    } catch(e) {
      error.textContent=e.message
      error.hidden=false
    } finally {submit.disabled=false}
  }
  el("#editor").showModal()
}
