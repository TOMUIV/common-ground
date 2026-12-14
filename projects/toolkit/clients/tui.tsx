/** @jsxImportSource @opentui/solid */
import { Plugin } from "@opencode/plugin/tui"
import { createSignal, createEffect, onCleanup } from "solid-js"
import { watch, lstatSync } from "node:fs"
import { resolve } from "node:path"
import * as desk from "./desk.mjs"

export default Plugin.define({
  id: "common-ground-desk",
  setup(context) {
    const location = (id?: string) => {
      const dir = id ? context.data.session.get(id)?.location?.directory
        : (context.location ?? context.data.location.default())?.directory
      return dir && resolve(dir) === resolve(process.cwd()) ? dir : undefined
    }
    const current = () => {
      const route = context.ui.router.current()
      return location(route.type === "session" ? route.sessionID : undefined)
    }
    const browse = async () => {
      const dir=current()
      const dialog=context.ui.dialog
      if (!dir) return dialog.alert({title:"Common Ground",message:"请在当前项目目录启动本地会话。"})
      const s=desk.snapshot(dir, Date.now())
      const stack=[s]
      while(stack.length && current()===dir) {
        const item=stack[stack.length-1]
        const rows=item.children||[]
        const title=stack.length===1 ? "Common Ground · "+s.title : item.title
        if(!rows.length || rows.every((x:any)=>!x.children?.length)){
          await dialog.alert({title,message:[item.detail,...rows.map((x:any)=>
            [x.title,x.detail].filter(Boolean).join(" · "))].filter(Boolean).join("\n")||"暂无任务"})
          stack.pop()
          continue
        }
        const index=await dialog.select<number>({
          title, placeholder:stack.length===1 ? s.summary||s.detail : "筛选 · Esc 返回",
          options:rows.map((x:any,i:number)=>({title:x.title,footer:x.detail,value:i}))
        })
        if(index===undefined)stack.pop()
        else if(rows[index])stack.push(rows[index])
        else return
      }
    }
    const card = (sessionID?: () => string, full=false, strip=false) => {
        const [label, setLabel] = createSignal("")
        createEffect(() => {
          const directory = sessionID
            ? context.data.session.get(sessionID())?.location?.directory
            : (context.location ?? context.data.location.default())?.directory
          setLabel("")
          if (!directory || resolve(directory) !== resolve(process.cwd())) return
          let timer: ReturnType<typeof setTimeout> | undefined
          const watchers: ReturnType<typeof watch>[] = []
          let debounce: ReturnType<typeof setTimeout> | undefined
          const refresh = () => {
            clearTimeout(timer)
            const s = desk.snapshot(directory, Date.now())
            if (strip) setLabel(desk.strip(s))
            else if (!s.detail) setLabel("Common Ground · " + s.title)
            else if(full) setLabel(["Common Ground   ↵ 查看详情 · Esc 关闭",s.title,s.detail,s.summary,
              ...s.children.flatMap((g:any)=>["",g.title+"  "+g.detail,
                ...g.children.slice(0,8).map((x:any)=>"  "+x.title+"   "+(x.detail||"")),
                ...(g.children.length>8?["  … /cg 筛选全部"]:[])])].filter(x=>x!=null).join("\n"))
            else if (!sessionID && s.glance) setLabel("Common Ground · " + s.title + "\n" + s.glance)
            else if (sessionID || s.indexed || s.summary) setLabel("Common Ground\n" + desk.compact(s))
            else setLabel("Common Ground · " + s.detail + "\n" +
              s.children.map(group => group.title + " " + group.detail).join("  "))
            if (Number.isFinite(s.next)) timer = setTimeout(refresh, Math.min(2147483647, Math.max(1,s.next-Date.now()+1)))
          }
          onCleanup(() => { clearTimeout(timer);clearTimeout(debounce);watchers.forEach(w=>w.close()) })
          refresh()
          const root=desk.projectRoot(directory) || directory
          if (!/^[/\\]{2}/.test(root)) for (const part of ["",".cg","buffer",".git/cg-local"]) {
            try {
              if (part.startsWith(".git") && !lstatSync(resolve(root,".git")).isDirectory()) continue
              const dir=resolve(root,part)
              if (!lstatSync(dir).isDirectory()) continue
              const w=watch(dir,{persistent:false},(_,file)=>{
                if (part || !file || [".cg","buffer"].includes(file.toLowerCase())) {
                  clearTimeout(debounce)
                  debounce=setTimeout(refresh,220)
                }
              })
              w.on("error",()=>w.close())
              watchers.push(w)
            } catch { /* Optional directories can be absent. */ }
          }
        })
        return <>{label() && <text onMouseDown={event=>{
          if(!full && event.button===0)void browse()
        }}>{label()}</text>}</>
    }
    const home = context.ui.slot({append:"home.footer", render: () => card()})
    const side = context.ui.slot({append:"sidebar.content", render: props => card(() => props.sessionID)})
    const ribbon = context.ui.slot({append:"session.composer.top", render: props => card(() => props.sessionID,false,true)})
    const panel = context.ui.slot({append:"session.panel", render: props =>
      props.name==="common-ground" ? <scrollbox flexGrow={1} focused={props.focused}
        onKeyDown={event=>{
          if(event.name!=="escape" && event.name!=="return")return
          event.preventDefault()
          event.stopPropagation()
          props.close()
          if(event.name==="return")void browse()
        }}>{card(()=>props.sessionID,true)}</scrollbox> : null})
    const keys = context.ui.slot({append:"app",render:()=>{
      context.keymap.layer(()=>({mode:"global",commands:[
      {id:"common-ground.browse", title:"Common Ground · 团队看板",group:"Common Ground",
       slash:{name:"cg"},palette:true,run:browse},
      {id:"common-ground.panel", title:"Common Ground · 会话面板",group:"Common Ground",
       slash:{name:"cgpanel"},palette:true,run:async()=>{
         if (context.ui.panel.current()?.name==="common-ground")context.ui.panel.close()
         else if (!current() || !context.ui.panel.open("common-ground"))await browse()
       }}
      ]}))
      return null
    }})
    return () => { home(); side(); ribbon(); panel(); keys() }
  }
})
