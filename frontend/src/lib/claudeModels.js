// Display names for the Claude models Pivot reports can come from.
const MODEL_NAMES = {
    "claude-haiku-5-5": "Claude Haiku 5.5",
    "claude-sonnet-5-5": "Claude Sonnet 5.5",
    "claude-sonnet-5": "Claude Sonnet 5",
    "claude-opus-5-5": "Claude Opus 5.5",
};

export function modelName(model) {
    return MODEL_NAMES[model] || model || "an AI model";
}
