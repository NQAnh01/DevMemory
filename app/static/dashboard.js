const el = s => document.querySelector(s)
const kinds = {flow:"Luồng",bug:"Lỗi",architecture:"Kiến trúc",rule:"Quy tắc"}
const states = {open:"Đang mở",fixed:"Đã sửa",draft:"Bản nháp",verified:"Đã xác minh"}
const engine = {missing:"Chưa tải E5",sleeping:"E5 đang nghỉ",active:"E5 đang chạy",error:"Lỗi E5"}
function node(tag,text) {
  const n=document.createElement(tag)
  n.textContent=text
  return n
}
async function fetchData(path, options) {
  const r=await fetch(path,options)
  if (r.status===401) { location.replace("/login"); throw new Error("Phiên đăng nhập đã hết hạn.") }
  if (r.status===409) throw new Error("Mã đã tồn tại hoặc ghi chú vừa thay đổi. Đọc lại trước khi lưu.")
  if (r.status===422) throw new Error("Kiểm tra định dạng, đường dẫn và nội dung có chứa dữ liệu bí mật.")
  if (r.status===403) throw new Error("Bạn không được phép thực hiện thao tác này.")
  if (!r.ok) throw new Error("Không đọc được dữ liệu. Kiểm tra lại Vault và cấu hình dự án.")
  return r.json()
}
let seq=0
async function search() {
  const id=++seq, project=el("#project").value, notes=el("#notes")
  const manage=el("#project").selectedOptions[0].dataset.manage==="1"
  const canWrite=el("#project").selectedOptions[0].dataset.write==="1"
  el("#new").hidden=el("#edit").hidden=!canWrite
  notes.replaceChildren()

  el("#info").textContent="Đang đọc bộ nhớ…"
  try {
    const data=await fetchData("/search",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({project,query:el("#q").value,kind:el("#kind").value||null,semantic:el("#semantic").checked})})
    if (seq!==id) return
    el("#engine").textContent=engine[data.encoder]
    for (const [field,title] of Object.entries(kinds)){
      const card=el("#stat-"+field)
      card.querySelector("b").textContent=data.counts[field]||0
      if(field==="bug") card.querySelector("small").textContent=data.open+" đang mở"
      card.setAttribute("aria-pressed",el("#kind").value===field)
    }
    const status={recent:"Gần đây",hybrid:"Từ khóa + ngữ nghĩa",keyword:"Từ khóa"}
    el("#info").textContent=status[data.mode]+" · "+data.items.length+" ghi chú (tối đa 50)"+
      (data.pending?" · Còn "+data.pending+" đoạn chờ lập chỉ mục":"")+
      (data.issues.length?" · Cần kiểm tra: "+data.issues.join(", "):"")
    if (!data.items.length) notes.append(node("p","Chưa có kết quả. Thử đổi bộ lọc hoặc thêm ghi chú mới."))
    for(const n of data.items){
      const row=node("button","")
      const glyph=el("#stat-"+n.kind+" .tile").cloneNode(true)
      const main=node("span",""), state=node("span",states[n.status])
      main.className="note-content"
      state.className="tag "+({open:"bug",fixed:"good",verified:"good",draft:"rule"}[n.status])
      main.append(node("small",kinds[n.kind]+" · "+(n.module||"shared")+" · "+n.updated.slice(0,10)),node("strong",n.title),node("span",n.excerpt))
      row.append(glyph,main,state)
      row.onclick=async()=>{
        try{
          const info=await fetchData("/notes/"+project+"/"+n.kind+"/"+n.key)
          if(seq!==id)return
          el("#detail h2").textContent=info.title
          el("#detail pre").textContent=[info.body,info.evidence&&"Xác minh\n"+info.evidence,...info.files,info.revision].filter(Boolean).join("\n\n")
          el("#edit").hidden=!canWrite||(!manage&&info.status==="verified")
          el("#edit").onclick=()=>openEditor(info)
          el("#detail").showModal()
        }catch(e){el("#info").textContent=e.message}
      }
      notes.append(row)
    }
  }catch(e){if(seq===id)el("#info").textContent=e.message}
}
if(el("#search")){
const projectParam=new URLSearchParams(location.search).get("project")
if([...el("#project").options].some(o=>o.value===projectParam)) el("#project").value=projectParam
for (const card of document.querySelectorAll("#stats button")) {
  card.onclick=()=>{el("#kind").value=el("#kind").value===card.dataset.kind?"":card.dataset.kind;search()}
}
el("#close").onclick=()=>el("#detail").close()
el("#new").onclick=()=>openEditor()
el("#cancel").onclick=()=>el("#editor").close()
el("#search").onsubmit=e=>{e.preventDefault();search()}
el("#project").onchange=()=>{history.replaceState(null,"","/?project="+el("#project").value);el("#q").value=""; search()}
el("#kind").onchange=search
el("#semantic").onchange=search
search()
}
window.addEventListener("pageshow",e=>{ if(e.persisted)location.reload() })

function openEditor(note={}) {
  const project = el("#project").value
  const form = el("#write"), fields = form.elements, error = el("#save-error")
  el("#detail").close()
  el("#editor-title").textContent = (note.hash ? "Chỉnh sửa" : "Ghi chú mới") + " · " + project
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
    const options=fields.kind.value==="bug"?["open","fixed"]:(el("#project").selectedOptions[0].dataset.manage==="1"?["draft","verified"]:["draft"])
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
      el("#kind").value=""
      await search()
    } catch(e) {
      error.textContent=e.message
      error.hidden=false
    } finally {submit.disabled=false}
  }
  el("#editor").showModal()
}
