import { Link } from "react-router-dom";

export default function NavItem({ label, href }) {
    return (
        <Link 
            to={href}
            className="
                flex-1
                group
                px-4
                py-2
                text-center
                text-sm
                font-semibold
                text-slate-400
                transition-all
                duration-200
                ease-out
                hover:-translate-y-0.5
                hover:scale-105
                hover:text-[#9fe2bf]
            "
        >
            <span
                className="
                    relative
                    inline-block
                    after:absolute
                    after:-bottom-1
                    after:left-0
                    after:h-px
                    after:w-0
                    after:bg-[#9fe2bf]
                    after:transition-all
                    after:duration-200
                    after:ease-out
                    group-hover:after:w-full
                "
            >
                {label}
            </span>
        </Link>
    );
}
