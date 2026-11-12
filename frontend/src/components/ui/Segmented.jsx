import { useSlidingIndicator } from "./useSlidingIndicator";

/**
 * A segmented control whose selection slides between options.
 * options: [[value, label], ...]
 */
export default function Segmented({ options, value, onChange, label, size = "md", className = "" }) {
    const [ref, style] = useSlidingIndicator(`${value}:${options.map(([key]) => key).join("|")}`);
    return <div ref={ref} role="group" aria-label={label} data-ready={Boolean(style)} className={`segmented ${size === "sm" ? "segmented-sm" : ""} ${className}`}>
        {style && <span aria-hidden="true" className="segmented-thumb" style={style} />}
        {options.map(([key, text]) => <button key={key} type="button" aria-pressed={value === key} data-active={value === key} onClick={() => onChange(key)} className="segmented-item">{text}</button>)}
    </div>;
}
