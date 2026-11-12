import Tabs from "./ui/Tabs";

export default function TeamSections({ team }) {
    const base = `/teams/${encodeURIComponent(team)}`;
    return <Tabs label="Team sections" className="mb-8 mt-6" items={[
        { key: "overview", label: "Overview", to: base },
        { key: "analytics", label: "Advanced analytics", to: `${base}/analytics` },
        { key: "transition", label: "Season transition", to: `${base}/transition` },
    ]} />;
}
