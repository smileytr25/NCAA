/**
 * Driving Courtside with a TV remote, inside the Google TV app (tv/CourtsideActivity, which adds "CourtsideTV" to
 * the user agent). The arrows move focus to the nearest control in that direction, OK presses it, and the page
 * scrolls a screenful at a time where controls are far apart so the text between them can still be read.
 * Back is the TV's: a page back, or out of the app from the first one.
 */

export const isTvApp = () => typeof navigator !== "undefined" && /CourtsideTV/.test(navigator.userAgent);

/**
 * A phone (not a tablet, computer, or TV): gets the phone app (src/phone). A TV's browser can call itself "Android ...
 * Mobile" too (the Pivot overlay's does), so TVs are ruled out first.
 */
export const isPhone = (userAgent = typeof navigator !== "undefined" ? navigator.userAgent : "") => !/CourtsideTV/.test(userAgent)
    && !/\bTV\b|Smart[_ ]?TV|GoogleTV|Android ?TV|AFT[A-Z]|BRAVIA|AppleTV/i.test(userAgent)
    && (/iPhone|iPod/.test(userAgent) || /Android.+Mobile/.test(userAgent));

const FOCUSABLE = [
    "a[href]", "button:not([disabled])", "input:not([disabled]):not([type=hidden])", "select:not([disabled])",
    "textarea:not([disabled])", "summary", "[tabindex]:not([tabindex='-1'])", "[role=button]", "[role=tab]",
    "[role=radio]", "[role=option]", "[role=menuitem]", "[contenteditable=true]",
].join(",");
const DIRECTIONS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right" };
const TYPING = /^(text|search|email|url|tel|password|number)$/;

const center = (rect) => ({ x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 });

/** How far from ``a``'s edge ``b`` lies in ``dir``, or null when it isn't that way at all. */
function distance(a, b, dir) {
    const ca = center(a), cb = center(b);
    const ahead = { up: ca.y - cb.y, down: cb.y - ca.y, left: ca.x - cb.x, right: cb.x - ca.x }[dir];
    if (ahead <= 1) return null;
    const vertical = dir === "up" || dir === "down";
    const gap = Math.max(0, { up: a.top - b.bottom, down: b.top - a.bottom, left: a.left - b.right, right: b.left - a.right }[dir]);
    // Sideways offset counts for nothing while the two overlap (a row of tabs, a column of cards).
    const side = vertical
        ? Math.max(0, Math.max(a.left, b.left) - Math.min(a.right, b.right))
        : Math.max(0, Math.max(a.top, b.top) - Math.min(a.bottom, b.bottom));
    const drift = vertical ? Math.abs(ca.x - cb.x) : Math.abs(ca.y - cb.y);
    return gap + side * 3 + drift * 0.3;
}

/** Whether ``b`` lines up with ``a`` across the direction of travel (shares some of its rows, or columns). */
function inLine(a, b, dir) {
    return dir === "up" || dir === "down"
        ? Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0
        : Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0;
}

/**
 * The candidate (``{rect}`` objects) to move to from ``from`` in ``dir``, or null. Controls in line with the current
 * one come first (left from a button goes to what's beside it, or the menu, not down into the row below); only when
 * nothing lines up does it move diagonally.
 */
export function pickNext(from, candidates, dir) {
    let best = null, bestScore = Infinity, bestInLine = false;
    for (const candidate of candidates) {
        const score = distance(from, candidate.rect, dir);
        if (score === null) continue;
        const lined = inLine(from, candidate.rect, dir);
        if ((lined && !bestInLine) || (lined === bestInLine && score < bestScore)) { best = candidate; bestScore = score; bestInLine = lined; }
    }
    return best;
}

/** True when moving to ``rect`` would skip more than most of a screen (scroll instead, so nothing's missed). */
export function tooFar(rect, dir, viewportHeight) {
    if (dir === "down") return rect.top > viewportHeight * 1.6;
    if (dir === "up") return rect.bottom < -viewportHeight * 0.6;
    return false;
}

function shown(element) {
    if (element.closest("[inert], [aria-hidden=true]")) return false;
    const rect = element.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return false;
    const style = getComputedStyle(element);
    return style.visibility !== "hidden" && style.display !== "none" && Number(style.opacity) > 0.05;
}

function candidates(except) {
    return [...document.querySelectorAll(FOCUSABLE)]
        .filter((element) => element !== except && !except?.contains(element) && shown(element))
        .map((element) => ({ element, rect: element.getBoundingClientRect() }));
}

/** Left and right belong to a text field's caret (and a slider's value) unless it's at the end. */
function keepsArrows(element, dir) {
    if (dir !== "left" && dir !== "right") return false;
    if (element.tagName === "INPUT" && element.type === "range") return true;
    const typing = element.tagName === "TEXTAREA" || (element.tagName === "INPUT" && TYPING.test(element.type)) || element.isContentEditable;
    if (!typing) return false;
    try {
        const { selectionStart: start, selectionEnd: end, value } = element;
        if (start == null) return true;
        return dir === "left" ? end > 0 : start < value.length;
    } catch {
        return true;
    }
}

function move(dir) {
    const active = document.activeElement && document.activeElement !== document.body ? document.activeElement : null;
    const viewport = window.innerHeight;
    if (active && keepsArrows(active, dir)) return false;
    // A scrolling box that takes the remote itself (``data-tv-scroll``, like Pivot's feed): up and down scroll it,
    // and only up from its top leaves it.
    if (active?.hasAttribute("data-tv-scroll") && (dir === "up" || dir === "down")) {
        const atEdge = dir === "up" ? active.scrollTop <= 0 : active.scrollTop + active.clientHeight >= active.scrollHeight - 1;
        if (!atEdge) {
            active.scrollBy({ top: (dir === "down" ? 1 : -1) * active.clientHeight * 0.6, behavior: "smooth" });
            return true;
        }
        if (dir === "down") return true;
    }
    let all = candidates(active);
    // A group (the TV's menu) is its own column: up and down stay inside it, and only left or right go in or out.
    const group = active?.closest("[data-focus-group]") || null;
    if (dir === "up" || dir === "down") all = all.filter(({ element }) => element.closest("[data-focus-group]") === group);
    let next;
    if (active) {
        next = pickNext(active.getBoundingClientRect(), all, dir);
    } else {  // Nothing focused yet (a new page): start at the first control on screen.
        next = all.filter(({ rect }) => rect.bottom > 0 && rect.top < viewport)
            .sort((a, b) => a.rect.top - b.rect.top || a.rect.left - b.rect.left)[0];
    }
    // Coming into a container from outside lands on its chosen entry (a menu's current screen, a tab row's
    // selected tab), not whichever item happens to be nearest.
    const container = next?.element.closest?.("[data-focus-entry], [role=tablist]");
    if (container && !container.contains(active)) {
        const entry = container.querySelector(container.dataset.focusEntry || "[role=tab][aria-selected=true]");
        if (entry) next = { element: entry, rect: entry.getBoundingClientRect() };
    }
    if (!next || tooFar(next.rect, dir, viewport)) {
        if (dir === "up" || dir === "down") window.scrollBy({ top: (dir === "down" ? 1 : -1) * viewport * 0.6, behavior: "smooth" });
        return true;
    }
    next.element.focus({ preventScroll: true });
    reveal(next.element);
    return true;
}

/**
 * Bring a newly focused control into view. In a side-scrolling row (``data-row-scroll``) the focused tile moves to
 * the row's start, the way TV launchers keep it, rather than peeking in at the edge; the page scrolls vertically
 * only as far as needed, leaving room above for the row's title.
 */
export function reveal(element) {
    const row = element.closest("[data-row-scroll]");
    if (!row) {
        element.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "smooth" });
        return;
    }
    const tiles = [...row.children];
    const first = tiles[0];
    const index = tiles.findIndex((tile) => tile.contains(element));
    const left = index <= 0 ? 0 : element.offsetLeft - (first?.offsetLeft ?? 0);
    row.scrollTo({ left: Math.min(left, row.scrollWidth - row.clientWidth), behavior: "smooth" });
    const rect = element.getBoundingClientRect();
    const above = 96, below = 40;
    if (rect.top < above) window.scrollBy({ top: rect.top - above, behavior: "smooth" });
    else if (rect.bottom > window.innerHeight - below) window.scrollBy({ top: rect.bottom - window.innerHeight + below, behavior: "smooth" });
}

const PRESSES_ITSELF = /^(A|BUTTON|INPUT|SELECT|TEXTAREA|SUMMARY)$/;

/** Turn on remote navigation for the TV app. */
export function installTvRemote() {
    document.documentElement.classList.add("tv-app");
    window.addEventListener("keydown", (event) => {
        if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
        const dir = DIRECTIONS[event.key];
        if (dir) {
            if (move(dir)) event.preventDefault();
            return;
        }
        // OK on a control that only listens for clicks (a role=button div, a card).
        const target = event.target;
        if (event.key === "Enter" && target instanceof HTMLElement && !PRESSES_ITSELF.test(target.tagName) && !target.isContentEditable) {
            event.preventDefault();
            target.click();
        }
    }, true);
}
