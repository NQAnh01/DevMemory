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
  if (!r.ok) throw new Error("Không đọc được dữ liệu. Kiểm tra lại Vault và cấu hình dự án.")
  return r.json()
}
let seq=0
async function search() {
  const id=++seq, project=el("#project").value, notes=el("#notes")
  notes.replaceChildren()
  el("#stats").replaceChildren()
  el("#info").textContent="Đang đọc bộ nhớ…"
  try {
    const data=await fetchData("/search",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({project,query:el("#q").value,kind:el("#kind").value||null,semantic:el("#semantic").checked})})
    if (seq!==id) return
    el("#engine").textContent=engine[data.encoder]
    for (const [field,title] of Object.entries(kinds)){
      const card=node("article",title)
      card.append(node("b",data.counts[field]||0))
      if(field==="bug") card.append(node("small",data.open+" đang mở"))
      el("#stats").append(card)
    }
    const status={recent:"Gần đây",hybrid:"Từ khóa + ngữ nghĩa",keyword:"Từ khóa"}
    el("#info").textContent=status[data.mode]+" · "+data.items.length+" ghi chú (tối đa 50)"+
      (data.pending?" · Còn "+data.pending+" đoạn chờ lập chỉ mục":"")+
      (data.issues.length?" · Cần kiểm tra: "+data.issues.join(", "):"")
    if (!data.items.length) notes.append(node("p","Chưa có kết quả. Thử đổi bộ lọc hoặc tạo ghi chú bằng memory_save trong Codex."))
    for(const n of data.items){
      const row=node("button","")
      row.append(node("small",kinds[n.kind]+" / "+states[n.status]+" · "+n.updated.slice(0,10)),node("h3",n.title),node("div",n.excerpt))
      row.onclick=async()=>{
        try{
          const info=await fetchData("/notes/"+project+"/"+n.kind+"/"+n.key)
          if(seq!==id)return
          el("dialog h2").textContent=info.title
          el("pre").textContent=[info.body,info.evidence&&"Xác minh\n"+info.evidence,...info.files,info.revision].filter(Boolean).join("\n\n")
          el("dialog").showModal()
        }catch(e){el("#info").textContent=e.message}
      }
      notes.append(row)
    }
  }catch(e){if(seq===id)el("#info").textContent=e.message}
}
el("#close").onclick=()=>el("dialog").close()
el("form").onsubmit=e=>{e.preventDefault();search()}
el("#project").onchange=()=>{el("#q").value=""; search()}
el("#kind").onchange=search
el("#semantic").onchange=search
search()
