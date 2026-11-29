import { Check } from "lucide-react";
import { STREAMING_SERVICES, useStreamingServices } from "../lib/streaming";
import TvSettings from "./TvSettings";

/** The streaming services the person subscribes to; games on their networks get a button that searches that service. */
export default function StreamingSettings() {
    const { selected, toggle } = useStreamingServices();
    return <section aria-labelledby="streaming-title" className="card p-6 sm:p-8">
        <h2 id="streaming-title" className="text-[17px] font-semibold text-slate-100">My streaming services</h2>
        <p className="mt-1.5 max-w-lg text-[14px] leading-6 text-slate-400">Games on a network your service carries get a button that opens it already searching for the matchup: the live airing, or the recording once it’s over. It uses your browser’s sign-in; Courtside never asks for your password.</p>
        <fieldset className="mt-5">
            <legend className="sr-only">Services you subscribe to</legend>
            <div className="flex flex-wrap gap-2">
                {STREAMING_SERVICES.map((service) => {
                    const on = selected.includes(service.id);
                    return <button key={service.id} type="button" aria-pressed={on} onClick={() => toggle(service.id)} className={`btn btn-sm ${on ? "btn-primary" : "btn-ghost"}`}>
                        {on && <Check aria-hidden="true" size={14} strokeWidth={2.4} />}{service.name}
                    </button>;
                })}
            </div>
        </fieldset>
        <p className="mt-4 text-[12px] leading-5 text-slate-500">Saved in this browser. Regional sports networks aren’t matched, since carriage depends on your zip code. A recording only shows up if your service recorded it.</p>
        <TvSettings />
    </section>;
}
