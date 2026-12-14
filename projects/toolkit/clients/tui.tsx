/** @jsxImportSource @opentui/solid */
import { Plugin } from "@opencode/plugin/tui"
import { createSignal, createEffect, onCleanup } from "solid-js"
import { watch, lstatSync } from "node:fs"
import { resolve } from "node:path"
import * as desk from "./desk.mjs"

export default Plugin.define({
  id: "common-ground-desk",
  setup(context) {
    const card = (sessionID?: () => string) => {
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
            if (!s.detail) setLabel("Common Ground · " + s.title)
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
                if (part || !file || ["board.html",".cg","buffer"].includes(file.toLowerCase())) {
                  clearTimeout(debounce)
                  debounce=setTimeout(refresh,220)
                }
              })
              w.on("error",()=>w.close())
              watchers.push(w)
            } catch { /* Optional directories can be absent. */ }
          }
        })
        return <text>{label()}</text>
    }
    const home = context.ui.slot({append:"home.footer", render: () => card()})
    const side = context.ui.slot({append:"sidebar.content", render: props => card(() => props.sessionID)})
    return () => { home(); side() }
  }
})
