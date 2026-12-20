import QtQuick
import qs.kit

// Claude beside the model it designs (#4626): the kit's ClaudeChat over `nightforge design chat` (lib/design_chat.py), one
// conversation per template of the user's own. What is written with none open, or with one of Forge's, makes one first.
ClaudeChat {
    id: pane
    required property var designs           // Designs
    required property var form              // Form
    command: form.store.command
    failure: form.store.failure
    canArgs: ["design", "chat", "-", "can"]
    chat: designs.id ? ["design", "chat", designs.id] : []
    where: designs.folder
    sayWith: form.typed.map(f => "--field=" + f)
    pasteArgs: ["design", "chat", "-"]      // a picture pasted or a file dropped goes with the message (#5528)
    emptyTitle: form.template && !form.template.empty ? "Change " + form.template.name + " with Claude" : "What do you need?"
    emptyText: form.template && !form.template.empty
        ? (designs.own ? "Say what should be different." : "Say what should be different. Forge's own stays as it is: the change is made to a copy, which is yours.")
        : "Say what it is for, and the sizes it must fit. Holders, boxes, adapters and spare parts come out well; figures and faces don't."
    startHint: form.template && !form.template.empty ? "A handle on the lid…" : "A headphone hook for a 28 mm desk…"
    onBegin: text => designs.begin(text, () => pane.send(text), () => { if (!pane.draft) pane.draft = text })
}
