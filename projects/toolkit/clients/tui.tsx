/** @jsxImportSource @opentui/solid */
import { Plugin } from "@opencode/plugin/tui"
import { createSignal, createEffect, onCleanup } from "solid-js"
import { watch } from "node:fs"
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
          let watcher: ReturnType<typeof watch> | undefined
          const refresh = () => {
            clearTimeout(timer)
            const s = desk.snapshot(directory, Date.now())
            if (sessionID) setLabel("Common Ground\n" + desk.compact(s))
            else setLabel(s.detail ? "Common Ground · " + s.detail + "\n" +
              s.children.map(group => group.title + " " + group.detail).join("  ") : "")
            if (Number.isFinite(s.next)) timer = setTimeout(refresh, Math.min(2147483647, Math.max(1,s.next-Date.now()+1)))
          }
          onCleanup(() => { clearTimeout(timer); watcher?.close() })
          refresh()
          try {
            watcher = watch(directory, {persistent:false}, (_, file) => {
              if (!file || file.toLowerCase() === "board.html") refresh()
            })
            watcher.on("error", () => watcher?.close())
          } catch { /* Show a dated snapshot even when watching is unavailable. */ }
        })
        return <text>{label()}</text>
    }
    const home = context.ui.slot({append:"home.footer", render: () => card()})
    const side = context.ui.slot({append:"sidebar.content", render: props => card(() => props.sessionID)})
    return () => { home(); side() }
  }
})
