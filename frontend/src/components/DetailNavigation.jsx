import { useLayoutEffect } from "react";
import { Link, useLocation, useNavigate, useNavigationType } from "react-router-dom";
import { BackLink } from "./ui";

const scrollPositions = new Map();
const sources = {
    "/today": "Game slate", "/stats": "Leaders", "/players": "Player search",
    "/model-evaluation": "Model evaluation", "/watchlists": "Watchlists",
};

export function DetailLink({ to, onClick, ...props }) {
    const location = useLocation();
    const { pathname, search, key } = location;
    const label = sources[pathname] || (pathname.startsWith("/teams/") ? "Team profile"
        : pathname.startsWith("/players/") ? "Player profile" : pathname.startsWith("/games/") ? "Game detail" : null);
    const params = new URLSearchParams(search);
    for (const name of [...params.keys()]) {
        if (name !== "as_of" && name !== "season") params.delete(name);
    }
    const [path, query = ""] = to.split("?");
    for (const [name, value] of new URLSearchParams(query)) params.set(name, value);
    const queryString = params.toString();
    const destination = queryString ? `${path}?${queryString}` : path;

    return <Link {...props} to={destination} state={label ? { returnLabel: label } : undefined} onClick={(event) => {
        if (label && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
            scrollPositions.delete(key);
            scrollPositions.set(key, window.scrollY);
            if (scrollPositions.size > 40) scrollPositions.delete(scrollPositions.keys().next().value);
        }
        onClick?.(event);
    }} />;
}

export function DetailBack({ to, children }) {
    const { state } = useLocation();
    const navigate = useNavigate();
    return <nav aria-label="Detail navigation" className="flex flex-wrap items-center gap-4">
        {state?.returnLabel && <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate(-1)}>
            Back to {state.returnLabel}
        </button>}
        <BackLink to={to}>{children}</BackLink>
    </nav>;
}

export function RoutePosition() {
    const { pathname, key } = useLocation();
    const action = useNavigationType();
    useLayoutEffect(() => {
        if (action === "REPLACE") return;
        const top = action === "POP" ? scrollPositions.get(key) || 0 : 0;
        window.scrollTo({ top, left: 0, behavior: "instant" });
        if (window.scrollY >= top || !top) return;
        // Detail origins can be briefly shorter while their data reloads.
        const observer = new ResizeObserver(() => {
            window.scrollTo({ top, left: 0, behavior: "instant" });
            if (window.scrollY >= top) observer.disconnect();
        });
        observer.observe(document.body);
        const stop = () => observer.disconnect();
        const timer = window.setTimeout(stop, 20000);
        window.addEventListener("wheel", stop, { once: true, passive: true });
        window.addEventListener("keydown", stop, { once: true });
        return () => {
            stop();
            clearTimeout(timer);
            window.removeEventListener("wheel", stop);
            window.removeEventListener("keydown", stop);
        };
    }, [action, key, pathname]);
    return null;
}
