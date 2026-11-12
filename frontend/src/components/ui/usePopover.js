import { useCallback, useEffect, useState } from "react";

/** Open state for a popover anchored inside `ref`; closes on outside press and Escape. */
export function usePopover(ref) {
    const [open, setOpen] = useState(false);
    const close = useCallback(() => setOpen(false), []);
    useEffect(() => {
        if (!open) return undefined;
        const onPointer = (event) => { if (!ref.current?.contains(event.target)) setOpen(false); };
        const onKey = (event) => {
            if (event.key !== "Escape") return;
            setOpen(false);
            ref.current?.querySelector("[aria-expanded]")?.focus();
        };
        document.addEventListener("pointerdown", onPointer);
        document.addEventListener("keydown", onKey);
        return () => { document.removeEventListener("pointerdown", onPointer); document.removeEventListener("keydown", onKey); };
    }, [open, ref]);
    return { open, setOpen, toggle: () => setOpen((value) => !value), close };
}
