const byId = id => document.getElementById(id)
const secret = byId('secret')
const message = byId('message')
function notify(text, error=false) {
  message.className = error ? 'error' : 'success'
  message.textContent = text
  message.hidden = false
}
for (const time of document.querySelectorAll('time')) {
  time.textContent = new Date(Number(time.dataset.time)*1000).toLocaleDateString('vi-VN')
}
for (const button of document.querySelectorAll('[data-copy]')) {
  button.onclick = async () => {
    const source = byId(button.dataset.copy)
    try {
      await navigator.clipboard.writeText(source.textContent)
      const old = button.textContent
      button.textContent = 'Đã sao chép'
      setTimeout(() => {button.textContent = old}, 1500)
    } catch {
      window.getSelection().selectAllChildren(source)
      button.textContent = 'Nhấn Ctrl+C để sao chép'
    }
  }
}
const issue = document.querySelector('form[data-action="token"]')
if (issue) {
  const {project, access} = issue.elements
  project.onchange = () => {
    const readOnly = project.selectedOptions[0].dataset.role === 'viewer'
    access.options[0].disabled=readOnly
    access.value=readOnly?'read':'write'
  }
  project.onchange()
}
const marker = byId('marker')
if (marker) {
  marker.oninput = () => {
    const {project, modules} = marker.elements
    byId('preview').textContent = modules.value.split(',').slice(0,16).map(part=>{
      const module = part.trim()
      return module+'/.devmemory.json\n'+JSON.stringify({version:1,project:project.value,module})
    }).join('\n\n')
  }
  marker.oninput()
  marker.onsubmit = async event => {
    event.preventDefault()
    const {project, modules} = marker.elements
    try {
      const response = await fetch('/bundle/'+project.value+'?modules='+encodeURIComponent(modules.value))
      if (response.status===401) {location.replace('/login');return}
      if (!response.ok) throw Error('Kiểm tra quyền và nhập tối đa 16 module khác nhau.')
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement('a')
      link.href = url
      link.download = 'devmemory-'+project.value+'.zip'
      link.click()
      setTimeout(()=>URL.revokeObjectURL(url),1000)
    } catch(e){notify(e.message,true)}
  }
}
byId('done').onclick=()=>secret.close()
secret.onclose=()=>{byId('value').textContent='';location.reload()}
window.addEventListener('pagehide',()=>{byId('value').textContent=''})
window.addEventListener('pageshow',event=>{if(event.persisted) location.reload()})
for (const form of document.querySelectorAll('form[data-action]')) {
  form.onsubmit = async event => {
    event.preventDefault()
    const data=Object.fromEntries(new FormData(form))
    const action=form.dataset.action
    if ((['reset','disable','password','revoke','unlink'].includes(action) || data.role==='remove') &&
        !confirm('Xác nhận thay đổi? Quyền truy cập liên quan sẽ bị thu hồi ngay.')) return
    const submit=form.querySelector('button')
    submit.disabled=true
    try {
      const response=await fetch('/team/'+action,{
        method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
      })
      if (response.status===401) {location.replace('/login');return}
      const result=await response.json().catch(()=>({}))
      if(!response.ok) throw Error(result.detail || 'Kiểm tra lại định dạng và các trường bắt buộc.')
      if(action==='token'){
        byId('value').textContent=result.token
        secret.showModal()
      } else if(action==='password') location.replace('/login')
      else {
        sessionStorage.setItem('dm-status', 'Đã lưu thay đổi.')
        location.hash=form.closest('section').id
        location.reload()
      }
    } catch(e){notify(e.message,true)}
    finally{submit.disabled=false}
  }
}
const saved=sessionStorage.getItem('dm-status')
if(saved){notify(saved);sessionStorage.removeItem('dm-status');setTimeout(()=>message.hidden=true,3500)}
