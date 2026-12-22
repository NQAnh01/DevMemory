// Project-specific feature catalog. No label is inferred from note text or paths.
const featureNav = (() => {
  let catalog, requestId=0
  const index=new Map(), expanded=new Set(), picked=new Set()
  const selector=()=>el("#feature-filter")
  const moduleFilter=()=>el("#module-filter")
  const active=()=>selector().value
  const label=f=>f.name && f.name!==f.code ? (f.parent?f.name:f.code+" · "+f.name) : f.code
  const caption=code=>index.has(code) ? label(index.get(code)) : code
  const types=["flow","rule","bug","architecture"]
  const children=code=>catalog.features.filter(f=>f.parent===code)
  const matches=(f,q)=>fold([f.code,label(f),f.description,...(f.urls||[])].join(" ")).includes(q)

  function renderHooks(result){
    const rows=el("#hook-rows"), links=el("#hook-links")
    const list=links.querySelector("ul")
    rows.replaceChildren()
    list.replaceChildren()
    for(const m of result.hook_metrics||[]){
      rows.append(node("strong",m.agent+" · "+m.model))
      const metrics=node("dl","")
      const fields=[[ui.hookCount,m.deliveries],[ui.hookInjected,m.injected],
        [ui.hookBaseline,m.baseline],[ui.hookDifference,m.baseline-m.injected]]
      if(m.requests)fields.push([ui.hookRequests,m.requests],[ui.hookInput,m.inputs],[ui.hookOutput,m.outputs])
      for(const [label,value] of fields){
        const pair=node("div","")
        pair.append(node("dt",label),node("dd",value.toLocaleString(document.documentElement.lang)))
        metrics.append(pair)
      }
      rows.append(metrics)
    }
    for(const link of result.link_suggestions||[]){
      const item=node("li",link.source+" → "+link.target)
      item.append(node("code",link.file+" → "+link.reference))
      list.append(item)
    }
    links.hidden=!list.childElementCount
    el("#hook-usage").hidden=!rows.childElementCount&&links.hidden
  }

  function action(text,run,style="text-link") {
    const btn=node("button",text)
    btn.type="button"
    btn.className=style
    btn.onclick=run
    return btn
  }
  function closeDrawer(){
    if(document.body.classList.contains("expanded")) el("header [data-collapse]").click()
  }
  function reveal(code){
    if(index.has(code)){
      expanded.add(code)
      if(index.get(code).parent)expanded.add(index.get(code).parent)
    }
  }
  function choose(code,kind=""){
    selector().value=code
    reveal(code)
    closeDrawer()
    changeKind(kind)
    window.scrollTo(0,0)
  }
  function tree(){
    const root=el("#feature-tree")
    root.replaceChildren()
    const q=fold(el("#tree-search").value.trim())
    function branch(code,name,level,items=[]){
      const line=node("div","")
      line.className="tree-row level-"+level
      const open=expanded.has(code)||!!(q && items.length)
      if(level){
        const caret=action("",()=>{
          if(open) expanded.delete(code)
          else expanded.add(code)
          tree()
          root.querySelector('[data-toggle="'+code+'"]')?.focus({preventScroll:true})
        },"tree-toggle")
        caret.dataset.toggle=code
        caret.setAttribute("aria-label",ui.expandFeature+" "+name)
        caret.setAttribute("aria-expanded",String(open))
        line.append(caret)
      }
      const btn=action("",()=>choose(code),"tree-choice")
      btn.dataset.feature=code
      btn.title=[name,...(index.get(code)?.urls||[])].join(" · ")
      if(active()===code) btn.setAttribute("aria-current","page")
      const title=node("span",name)
      if(level===2&&index.get(code).urls?.length)title.append(node("small",index.get(code).urls[0]))
      btn.append(title,node("b",catalog.counts[code||"all"]||0))
      line.append(btn)
      root.append(line)
      if(!open || !level)return
      for(const f of items)branch(f.code,label(f),2)
      const group=node("div","")
      group.className="kind-branch level-"+level
      for(const kind of types){
        const leaf=action(kinds[kind],()=>choose(code,kind),"kind-leaf")
        leaf.dataset.kind=kind
        leaf.dataset.parent=code
        if(active()===code && el("#kind").value===kind)leaf.setAttribute("aria-current","page")
        group.append(leaf)
      }
      root.append(group)
    }
    branch("",ui.allFeatures,0)
    branch("unclassified",ui.unclassified,0)
    let visible=0
    for(const f of children("")){
      const subs=children(f.code)
      const matching=subs.filter(child=>matches(child,q))
      if(!matches(f,q)&&!matching.length)continue
      branch(f.code,label(f),1,matches(f,q)?subs:matching)
      visible++
    }
    if(!visible) root.append(node("p",ui.noFeatures))
    if(catalog.source)root.append(action(ui.catalogTitle,()=>openLinked(catalog.source,"shared-feature-taxonomy"),"catalog-link"))
    const rights=el("#project").selectedOptions[0].dataset
    if(catalog.state!=="ambiguous"&&rights.write==="1"&&(!catalog.verified||rights.manage==="1")){
      root.append(action(ui.menuAdd,openMenu,"catalog-link"))
    }
  }
  async function openMenu(){
    closeDrawer()
    const project=el("#project").value
    const key="shared-feature-taxonomy"
    try{
      const info=catalog.source ? await fetchData("/notes/"+project+"/"+catalog.source+"/"+key) :
        {kind:"architecture",module:"shared",key,title:ui.catalogTitle}
      if(project!==el("#project").value)return
      if(info.status==="verified"&&el("#project").selectedOptions[0].dataset.manage!=="1"){
        showDetail(info,true,false)
        return
      }
      openEditor(info,true)
    }catch(error){el("#info").textContent=error.message}
  }
  function setupMenu(visible){
    const helper=el("#menu-entry")
    helper.hidden=!visible
    const submit=el("#write [type=submit]")
    submit.disabled=visible
    if(!visible)return
    const group=el("#menu-group"),name=el("#menu-name"),route=el("#menu-route")
    const error=el("#menu-error")
    group.replaceChildren(new Option(ui.chooseFeature,""),...children("").map(f=>new Option(f.code,f.code)))
    group.value=index.get(active())?.parent||index.get(active())?.code||""
    name.value=route.value=error.textContent=""
    el("#menu-confirm").checked=false
    el("#insert-menu").onclick=()=>{
      const parent=group.value, title=name.value.trim(), path=route.value.trim()
      if(!parent||!title||!/^\/[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*\/?$/.test(path)||!el("#menu-confirm").checked){
        error.textContent=ui.menuInvalid
        return
      }
      const code=parent+"."+path.replace(/^\/|\/$/g,"").replaceAll("/",".").toUpperCase()
      const body=el("#write [name=body]")
      const line=document.documentElement.lang==="vi" ?
        'Nhóm '+parent+', Chức năng: "'+title+'", Route: '+path :
        'Group '+parent+', Menu: "'+title+'", Route: '+path
      if(code.length>96||index.has(code)||children(parent).some(f=>f.urls?.includes(path))){
        error.textContent=ui.menuConflict
        return
      }
      const next=(body.value ? body.value+"\n\n":"")+line
      if(next.length>body.maxLength){error.textContent=ui.invalidNote;return}
      body.value=next
      helper.hidden=true
      submit.disabled=false
      body.focus()
      body.setSelectionRange(next.length,next.length)
      body.scrollTop=body.scrollHeight
    }
  }
  async function openLinked(kind,key){
    closeDrawer()
    const project=el("#project").value
    const rights=el("#project").selectedOptions[0].dataset
    try {
      const info=await fetchData("/notes/"+project+"/"+kind+"/"+key)
      if(project===el("#project").value)showDetail(info,rights.write==="1",rights.manage==="1")
    }catch(error){el("#info").textContent=error.message}
  }
  function overview(){
    const code=active(), f=index.get(code), unknown=code==="unclassified"
    const up=el("#up-feature")
    up.hidden=!code
    up.querySelector("span").textContent=f?.parent || ui.allFeatures
    up.onclick=()=>choose(f?.parent||"")
    const heading=el("#knowledge-heading")
    heading.querySelector("h1").textContent=f?label(f):unknown?ui.unclassified:ui.knowledge
    heading.querySelector("p").textContent=f?[f.urls?.[0],f.description].filter(Boolean).join(" · ")||ui.descEmpty:unknown?ui.unclassifiedHint:ui.featureIntro
    const details=el("#feature-summary")
    details.hidden=!f
    if(f){
      const paths=el("#feature-paths div")
      paths.replaceChildren()
      if(f.urls?.length){
        paths.append(node("strong","URL"))
        for(const path of f.urls)paths.append(node("code",path))
      }
      let count=f.urls?.length||0
      for(const [key,title] of [["client","Client"],["api","API"],["evidence",ui.proof]]){
        if(key==="evidence"&&!f[key].length)continue
        paths.append(node("strong",title))
        if(!f[key].length)paths.append(node("p",ui.emptyPaths))
        else for(const path of f[key])paths.append(node("code",path))
        if(key!=="evidence")count+=f[key].length
      }
      el("#feature-paths summary span").textContent=count
      el("#feature-flows summary span").textContent=f.flows.length
      const flows=el("#feature-flows div")
      flows.replaceChildren()
      if(!f.flows.length)flows.append(node("p",ui.emptyFlows))
      for(const flow of f.flows){
        const btn=action(flow.title,()=>openLinked("flow",flow.key),"flow-link")
        btn.append(node("small",states[flow.status]))
        flows.append(btn)
      }
    }
    const notice=el("#catalog-notice")
    notice.replaceChildren()
    if(unknown||catalog.review.length){
      const report=node("a",ui.featureReport)
      report.id="feature-report"
      report.href="/features/"+el("#project").value+"/review.md"
      report.download=""
      notice.append(report)
    }
    for(const related of f?.related||[]){
      notice.append(action(ui.relatedFeatures+" · "+caption(related),()=>choose(related)))
    }
    const message={missing:ui.catalogMissing,unreadable:ui.catalogUnreadable,ambiguous:ui.catalogConflict}[catalog.state]
    if(message)notice.append(node("span",message))
    if(catalog.skipped)notice.append(node("span",ui.catalogSkipped+" · "+catalog.skipped))
    if(catalog.source&&(message||catalog.skipped))notice.append(action(ui.catalogTitle,()=>openLinked(catalog.source,"shared-feature-taxonomy")))
    if(catalog.review.length){
      const review=node("details","")
      review.append(node("summary",ui.unavailableLabels+" · "+catalog.review.length))
      for(const note of catalog.review)review.append(action(note.key+" · "+note.codes.join(", "),()=>openLinked(note.kind,note.key)))
      notice.append(review)
    }
    notice.hidden=!notice.childElementCount
  }
  function sync(){
    if(!catalog)return
    const code=active()
    el("#global-search").hidden=!code
    el("#clear-scope").hidden=!(code||moduleFilter().value||el("#kind").value||el("#q").value)
    const url=new URL(location.href)
    for(const [key,value] of Object.entries({project:el("#project").value,feature:code,module:moduleFilter().value,kind:el("#kind").value,status:el("#status-filter").value})){
      if(value)url.searchParams.set(key,value)
      else url.searchParams.delete(key)
    }
    if(location.href!==url.href){
      const before=new URLSearchParams(location.search)
      const navigate=before.has("project")&&["project","feature"].some(k=>before.get(k)!==url.searchParams.get(k))
      if(navigate)history.pushState(null,"",url)
      else history.replaceState(null,"",url)
    }
    tree()
    overview()
  }
  async function loadProject(restore=false,page=1){
    const id=++requestId
    ++seq
    clearTimeout(timer)
    updateExport(null)
    const project=el("#project").value
    const params=restore?new URLSearchParams(location.search):new URLSearchParams()
    const kind=params.get("kind")||""
    catalog=null
    index.clear()
    expanded.clear()
    el("#tree-search").value=""
    el("#feature-tree").replaceChildren()
    el("#up-feature").hidden=true
    el("#knowledge-heading h1").textContent=ui.knowledge
    el("#knowledge-heading p").textContent=ui.featureIntro
    el("#hook-usage").hidden=el("#context-usage").hidden=el("#feature-summary").hidden=el("#catalog-notice").hidden=true
    el("#notes").replaceChildren()
    el("#info").textContent=ui.loading
    el("#new").disabled=true
    el("#toolbar").inert=true
    if(!restore)el("#q").value=""
    try{
      const result=await fetchData("/features/"+project)
      if(id!==requestId)return
      catalog=result
      renderHooks(result)
      const usage=el("#context-usage"), metrics=result.context_stats
      usage.hidden=!metrics
      if(metrics){
        metrics.average=Math.round(metrics.tokens/metrics.calls)
        for(const cell of usage.querySelectorAll("[data-usage]")){
          cell.textContent=metrics[cell.dataset.usage].toLocaleString(document.documentElement.lang)
        }
      }
      selector().replaceChildren(new Option(ui.allFeatures,""),new Option(ui.unclassified,"unclassified"))
      for(const f of children("")){
        for(const row of [f,...children(f.code)]){
          index.set(row.code,row)
          selector().add(new Option((row.parent?"↳ ":"")+label(row),row.code))
        }
      }
      moduleFilter().replaceChildren(new Option(ui.allModules,""),...catalog.modules.map(m=>new Option(m,m)))
      const code=params.get("feature")
      if(code==="unclassified"||index.has(code)){
        selector().value=code
        reveal(code)
      }
      if(catalog.modules.includes(params.get("module")))moduleFilter().value=params.get("module")
      el("#new").disabled=false
      el("#toolbar").inert=false
      await changeKind(types.includes(kind)?kind:"",params.get("status"),page)
    }catch(error){
      if(id===requestId){
        el("#catalog-notice").textContent=ui.catalogError
        el("#catalog-notice").hidden=false
        el("#info").textContent=error.message
      }
    }
  }
  function chips(container,codes,interactive=false){
    container.replaceChildren()
    container.className="feature-tags"
    for(const code of codes.length?codes:["unclassified"]){
      const known=code==="unclassified"||index.has(code)
      const name=code==="unclassified"?ui.unclassified:caption(code)
      const badge=interactive&&known?action(name,()=>{el("#detail").close();choose(code)},"feature-tag"):node("span",name)
      badge.className="feature-tag"+(code==="unclassified"?" untagged":"")
      badge.title=known?code:ui.unknownCode
      container.append(badge)
    }
  }
  function showLabels(){
    const wrap=el("#picked-features")
    wrap.replaceChildren()
    if(!picked.size)wrap.append(node("small",ui.unclassified))
    for(const code of picked)wrap.append(action(caption(code)+" ×",()=>{picked.delete(code);showLabels();choices()},"feature-tag"))
  }
  function choices(){
    const options=el("#label-options")
    const q=fold(el("#label-search").value.trim())
    options.replaceChildren()
    for(const f of index.values()){
      if(q&&!matches(f,q))continue
      const labelBox=node("label",""),input=document.createElement("input")
      input.type="checkbox"
      input.value=f.code
      input.checked=picked.has(f.code)
      input.onchange=()=>{
        if(input.checked)picked.add(f.code)
        else picked.delete(f.code)
        showLabels()
      }
      const text=node("span",(f.parent?f.parent+" › ":"")+label(f))
      text.title=f.code
      if(f.parent || f.urls?.length)text.append(node("small",[...(f.urls||[]),...f.evidence,...f.client,...f.api].join(" · ")))
      labelBox.append(input,text)
      options.append(labelBox)
    }
    if(!options.childElementCount)options.append(node("p",ui.noFeatures))
  }
  function edit(codes){
    picked.clear()
    for(const code of codes||[])picked.add(code)
    el("#label-search").value=""
    el("#feature-picker details").open=false
    showLabels()
    choices()
  }
  function init(){
    el("#tree-search").oninput=()=>{if(catalog)tree()}
    el("#label-search").oninput=choices
    el("#label-search").onkeydown=e=>{if(e.key==="Enter")e.preventDefault()}
    selector().onchange=()=>{reveal(active());search();window.scrollTo(0,0)}
    moduleFilter().onchange=()=>search()
    el("#global-search").onclick=()=>{selector().value="";search();el("#q").focus();window.scrollTo(0,0)}
    el("#clear-scope").onclick=()=>{
      moduleFilter().value=el("#q").value=""
      el("#tree-search").value=""
      choose("")
    }
    el("#project").onchange=()=>{loadProject();window.scrollTo(0,0)}
    window.addEventListener("popstate",()=>{
      const project=new URLSearchParams(location.search).get("project")
      if(![...el("#project").options].some(o=>o.value===project))return
      el("#detail").close()
      el("#editor").close()
      if(el("#project").value!==project)el("#q").value=""
      el("#project").value=project
      loadProject(true)
    })
    loadProject(true)
  }
  return {init,sync,edit,chips,setupMenu,labels:()=>[...picked],refresh:page=>loadProject(true,page)}
})()
