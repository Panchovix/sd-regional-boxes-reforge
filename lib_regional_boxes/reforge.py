"""Protect the object delimiters in Regional Boxes prompts from Dynamic Prompts."""

import json
import re


# Skip quoted strings so {red|blue} and wildcards in captions still work.
_OBJECT_TOKENS = re.compile(r'"(?:\\.|[^"\\])*"|[{}]')


def escape_layout(prompt):
    if not isinstance(prompt, str) or not prompt.lstrip().startswith("{"):
        return prompt
    start = len(prompt) - len(prompt.lstrip())
    try:
        layout, end = json.JSONDecoder().raw_decode(prompt, start)
    except (ValueError, RecursionError):
        return prompt
    if not isinstance(layout, dict) or not (
        (isinstance(layout.get("summary"), dict) and isinstance(layout.get("items"), list))
        or isinstance(layout.get("layers"), list)
        or isinstance(layout.get("compositional_deconstruction"), dict)
        or ("subjects_lifecycle" in layout and "events" in layout)
    ):
        return prompt
    protected = _OBJECT_TOKENS.sub(lambda m: "\\" + m[0] if len(m[0]) == 1 else m[0], prompt[:end])
    return protected + prompt[end:]


def prepare_layouts(p, opts):
    """Escape once, before setup_prompts, only for the standard variant parser."""
    if getattr(p, "_ad_restore_call", False):
        return
    if (getattr(opts, "dp_parser_variant_start", "{"), getattr(opts, "dp_parser_variant_end", "}")) != ("{", "}"):
        return
    for script in getattr(getattr(p, "scripts", None), "alwayson_scripts", ()):
        if not type(script).__module__.startswith("sd_dynamic_prompts."):
            continue
        args = p.script_args[script.args_from:script.args_to]
        # reForge's Dynamic Prompts script takes enabled first and Jinja at index 13.
        if not args or not args[0] or (len(args) > 13 and args[13]):
            return
        for key in ("prompt", "hr_prompt"):
            value = getattr(p, key, None)
            if value:
                setattr(p, key, [escape_layout(s) for s in value] if isinstance(value, list) else escape_layout(value))
        return
