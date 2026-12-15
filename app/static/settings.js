const byId = id => document.getElementById(id)
const secret = byId('secret')
const message = byId('message')
function notify(text, error=false) {
  message.className = error ? 'error' : 'success'
  message.textContent = text
  message.hidden = false
}
for (const time of document.querySelectorAll('time')) {
  if(time.closest(".expiry") && time.dataset.time*1000<=Date.now()) {time.parentNode.classList.add("expired");time.previousSibling.textContent=ui.expired+" "}
  time.textContent = new Date(Number(time.dataset.time)*1000).toLocaleDateString(document.documentElement.lang)
}
for (const button of document.querySelectorAll('[data-copy]')) {
  button.onclick = async () => {
    const source = byId(button.dataset.copy)
    try {
      await navigator.clipboard.writeText(source.textContent)
      const old = Array.from(button.childNodes)
      button.textContent = ui.copied
      setTimeout(() => {button.replaceChildren(...old)}, 1500)
    } catch {
      window.getSelection().selectAllChildren(source)
      button.textContent = ui.manualCopy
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
      if (!response.ok) throw Error(ui.invalidModules)
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement('a')
      link.href = url
      link.download = 'devmemory-'+project.value+'.zip'
      link.click()
      setTimeout(()=>URL.revokeObjectURL(url),1000)
    } catch(e){notify(e instanceof TypeError?ui.network:e.message,true)}
  }
}
const memberQuery=byId('member-q')
const projectFilter=byId('project-filter')
const roleFilter=byId('role-filter')
const rows=[...document.querySelectorAll('[data-member]')]
if (memberQuery) {
  const filter=()=>{
    const query=memberQuery.value.trim().toLowerCase()
    const visible=new Set()
    for (const row of rows) {
      const {member,project,role}=row.dataset
      row.hidden = !member.toLowerCase().includes(query) ||
        (projectFilter.value && project!==projectFilter.value && role!=='root') ||
        (roleFilter.value && role!==roleFilter.value)
      if (!row.hidden) visible.add(member)
    }
    byId('member-count').textContent=visible.size+" "+(visible.size===1?ui.oneMember:ui.manyMembers)
    byId('no-members').hidden=visible.size>0
  }
  const reset=(project='')=>{
    memberQuery.value=roleFilter.value=''
    projectFilter.value=project
    filter()
  }
  memberQuery.oninput=projectFilter.onchange=roleFilter.onchange=filter
  byId('reset-filter').onclick=()=>reset()
  document.querySelectorAll('[data-filter]').forEach(a=>a.onclick=()=>reset(a.dataset.filter))
  filter()
}
const manage=byId('manage')
let current={}
for (const button of document.querySelectorAll('[data-manage]')) {
  button.onclick=()=>{
    const {member,project,role,state}=button.closest('tr').dataset
    current={user:member,project,role}
    byId('manage-name').textContent=member+(project?' · '+project:'')
    for(const item of manage.querySelectorAll('[data-open]')){
      const action=item.dataset.open
      item.hidden=(action==='remove'&&!project) || (action==='disable'&&state==='disabled') ||
        (action==='enable'&&state==='enabled')
    }
    manage.showModal()
  }
}
const sectionFor={create:'members',role:'members',remove:'members',reset:'members',disable:'members',enable:'members',
  token:'connect',revoke:'connect',project:'projects',remote:'repositories',unlink:'repositories'}
for (const b of document.querySelectorAll('[data-dismiss]')) b.onclick=()=>b.closest('dialog').close()
for (const button of document.querySelectorAll('[data-open]')) {
  button.onclick=()=>{
    const {open,target,device,label,remote}=button.dataset
    const modal=byId('dlg-'+open)
    const form=modal.querySelector('form')
    const fromMember=button.closest('#manage')
    const data=fromMember?current:{device,label,remote,project:target||projectFilter?.value}
    if (fromMember) manage.close()
    form.reset()
    for(const key of ['user','device','remote','project','role']) {
      if(data[key] && form.elements[key] && !(key==='role' && open==='remove') &&
          !(key==='project' && open==='project')) form.elements[key].value=data[key]
    }
    for(const span of form.querySelectorAll('[data-bind]')) span.textContent=data[span.dataset.bind]
    if(open==='token') form.elements.project.onchange()
    if(open==='role'){
      const {user,project,role}=form.elements
      const sync=()=>{
        const found=rows.find(r=>r.dataset.member.toLowerCase()===user.value.toLowerCase() && r.dataset.project===project.value)
        role.value=found?.dataset.role||'developer'
      }
      user.onchange=project.onchange=sync
      sync()
    }
    form.querySelector('.error').hidden=true
    modal.showModal()
  }
}
for (const dialog of document.querySelectorAll('dialog:not(#secret)')) {
  dialog.addEventListener('close',()=>{
    for(const field of dialog.querySelectorAll('[type=password]')) field.value=''
  })
}
byId('done').onclick=()=>secret.close()
secret.onclose=()=>{
  byId('value').textContent=''
  history.replaceState(null,'','#connect')
  location.reload()
}
window.addEventListener('pagehide',()=>{byId('value').textContent=''})
window.addEventListener('pageshow',event=>{if(event.persisted)location.reload()})
const done={create:ui.created,role:ui.roleSaved,project:ui.projectSaved,revoke:ui.revoked,
  disable:ui.disabled,enable:ui.enabled,reset:ui.resetDone,remote:ui.linked,unlink:ui.unlinked}
for (const form of document.querySelectorAll('form[data-action]')) {
  form.onsubmit=async event=>{
    event.preventDefault()
    const action=form.dataset.action
    const data=Object.fromEntries(new FormData(form))
    const submit=form.querySelector('button[type=submit]') || form.querySelector('button')
    const error=form.querySelector('.error')
    const modal=form.closest('dialog')
    submit.disabled=true
    if(error) error.hidden=true
    try {
      const response=await fetch('/team/'+action,{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
      })
      if(response.status===401){location.replace('/login');return}
      const result=await response.json().catch(()=>({}))
      if(!response.ok) throw Error(result.detail || ui.badForm)
      if(action==='token'){
        modal.close()
        byId('value').textContent=result.token
        secret.showModal()
      } else if(action==='password') location.replace('/login')
      else {
        try{sessionStorage.setItem('dm-status',data.role==='remove'?ui.removed:done[action])}catch{}
        history.replaceState(null,'','#'+sectionFor[action])
        location.reload()
      }
    } catch(e) {
      if (error && modal.open) {
        error.textContent=e instanceof TypeError?ui.network:e.message
        error.hidden=false
        error.scrollIntoView({block:'nearest'})
      } else notify(e instanceof TypeError?ui.network:e.message,true)
    } finally {submit.disabled=false}
  }
}
try{
  const saved=sessionStorage.getItem('dm-status')
  if(saved){notify(saved);sessionStorage.removeItem('dm-status');setTimeout(()=>message.hidden=true,3500)}
}catch{}
