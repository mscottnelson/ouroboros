// Adopt sessions (off until switched on in Settings › Plugins): bring your own Claude Code and Codex sessions in as
// tasks that resume them. Its Settings page and the palette open the modal (modal.tsx). The first-run offer, while
// there are no tasks, comes from the Tasks plugin, so it shows with this switch off too.
import { definePlugin } from '@client/kernel.ts'
import { Btn } from '@client/ui.tsx'
import { openAdopt } from './modal.tsx'

function AdoptSettings() {
  return (
    <>
      <p className="hint">Your own Claude Code and Codex sessions on this machine, from the last two weeks, become tasks that resume them with their whole history.</p>
      <div className="acts" style={{ justifyContent: 'flex-start' }}>
        <Btn kind="pri" onClick={() => openAdopt()}>Adopt sessions…</Btn>
      </div>
    </>
  )
}

export default definePlugin({
  name: 'adopt',
  setup(reg) {
    reg.settings.push({ name: 'Adopt sessions', icon: 'tasks', order: 70, scope: 'all', View: AdoptSettings })
    reg.commands.push({ id: 'adopt.open', title: 'Adopt sessions', area: 'Tasks', icon: 'tasks', words: 'import resume claude codex sessions', run: () => openAdopt() })
  },
})
