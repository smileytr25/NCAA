const SIZES = { sm: "btn-sm", md: "", lg: "btn-lg" };

/** One button system: primary, secondary, outline, ghost, accent-ghost, danger-ghost. */
export function Button({ as: Component = "button", variant = "secondary", size = "md", icon: Icon, iconRight: IconRight, className = "", children, ...props }) {
    const iconSize = size === "sm" ? 15 : 16;
    const extra = Component === "button" && !props.type ? { type: "button" } : {};
    return <Component {...extra} {...props} className={`btn btn-${variant} ${SIZES[size]} ${className}`}>
        {Icon && <Icon aria-hidden="true" size={iconSize} strokeWidth={2} />}
        {children}
        {IconRight && <IconRight aria-hidden="true" size={iconSize} strokeWidth={2} />}
    </Component>;
}

export function IconButton({ as: Component = "button", icon: Icon, label, filled = false, size = 18, className = "", ...props }) {
    const extra = Component === "button" && !props.type ? { type: "button" } : {};
    return <Component {...extra} aria-label={label} title={label} {...props} className={`icon-btn ${filled ? "icon-btn-filled" : ""} ${className}`}>
        <Icon aria-hidden="true" size={size} strokeWidth={1.9} />
    </Component>;
}
