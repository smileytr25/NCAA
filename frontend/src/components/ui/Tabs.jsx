import { NavLink, useLocation } from "react-router-dom";
import { useSlidingIndicator } from "./useSlidingIndicator";

/**
 * Underlined tabs with one indicator that travels to the active tab.
 * items: [{ key, label, count?, to? }]. Items with `to` render as route links.
 * Pass `panelId` to use tab/tabpanel semantics; otherwise buttons are toggles.
 */
export default function Tabs({ items, value, onChange, label, panelId, className = "" }) {
    const { pathname } = useLocation();
    const [ref, style] = useSlidingIndicator(`${value}:${pathname}:${items.map((item) => `${item.key}${item.count ?? ""}`).join("|")}`);
    const tablist = Boolean(panelId);
    return <nav ref={ref} aria-label={label} role={tablist ? "tablist" : undefined} data-ready={Boolean(style)} className={`tabs ${className}`}>
        {items.map((item) => {
            const content = <>{item.label}{item.count ? <span className="count">{item.count}</span> : null}</>;
            if (item.to) return <NavLink key={item.key} to={item.to} end className="tab">{content}</NavLink>;
            const active = value === item.key;
            const semantics = tablist
                ? { role: "tab", id: `${item.key}-tab`, "aria-selected": active, "aria-controls": panelId }
                : { "aria-pressed": active };
            return <button key={item.key} type="button" {...semantics} data-active={active} onClick={() => onChange(item.key)} className="tab">{content}</button>;
        })}
        {style && <span aria-hidden="true" className="tabs-indicator" style={style} />}
    </nav>;
}
